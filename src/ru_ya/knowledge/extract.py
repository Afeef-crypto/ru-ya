"""Turn numbered clauses into rules with an LLM, then reject anything malformed."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from ru_ya.knowledge.arabic import forms, tokens
from ru_ya.knowledge.rules import (
    CONDITION_KINDS,
    CONTENT_FLAGS,
    POLARITIES,
    Condition,
    Rule,
)
from ru_ya.knowledge.segment import Clause
from ru_ya.llm.client import LLMClient, LLMError

log = logging.getLogger(__name__)

WINDOW = 30
CONTEXT = 8
MAX_RULE_CLAUSES = 5
AUDIT_BATCH = 25

SYSTEM = """You convert classical Arabic dream-interpretation manuals into structured rules.

You receive numbered clauses from one book. Extract every interpretation in the clauses marked EXTRACT. \
Clauses marked CONTEXT only help you resolve pronouns and the current topic; do not extract from them.

A rule says: IF the dream contains this THEN it means that. For each rule return:
- clauses: the numbers of the clause(s) that state it, consecutive, as few as possible (at most 5).
- symbol: the main thing, being or act seen in the dream, as a short lowercase singular English noun \
("snake", "tooth", "flying", "deceased person"). Resolve pronouns: in "if he kills it" within the snake \
entry, the symbol is "snake". An unnamed subject is the entry's topic: in "if he was on a bed" within the \
entry on the dead, the symbol is "dead person" and the condition is "The dead person is on a bed". Put qualities in conditions, not in the symbol: "dry clay" is symbol "clay" \
with the condition "The clay is dry". Never use "dream", "dreamer" or "he" as a symbol.
- symbol_ar: the same symbol as a bare singular Arabic noun without the article ("حية").
- conditions: every circumstance the book requires BEYOND the symbol simply being present. One atomic \
fact each, a short English sentence that names its participants explicitly: "The dreamer kills the snake", \
"The snake is black", "The snake is in the dreamer's house", "The dreamer is ill". \
Keep who does what to whom exactly right. A clause that continues the \
previous case ("and it is said...", "then that is...") repeats that case's conditions. Leave the list EMPTY when the book gives a general meaning for the symbol.
- meaning: what the book says it signifies, translated faithfully and completely in one English sentence \
starting with a verb or noun phrase ("Victory over an enemy"). It must make sense on its own: write "An enemy \
greater in cunning", not "Greater in cunning". Do not soften, add or explain.
- polarity: good, bad, mixed or neutral, for the dreamer, according to the book.
- flags: any of death, sexual, slavery, sectarian, violence, illness that the rule's text or meaning involves.

Alternatives joined by "or" in the condition: if they share one meaning, write them as ONE condition with "or" \
("The snake comes out of the dreamer's ear or navel"), never as two conditions, which would require both. \
If they have different meanings, write separate rules.
Skip: chains of narration, Qur'an verses quoted as proof, poetry, author's remarks, anecdotes about named \
people, and general advice on how to interpret. If a clause is too garbled to translate confidently, skip it. \
Returning no rules is correct when there are none.

Example. In the snake entry:
[7] فإن قتلها ظفر بعدو
[8] فإن لدغته في بيته ناله مكروه والبيض منها أعداء ضعاف
gives three rules:
{"clauses":[7],"symbol":"snake","symbol_ar":"حية","conditions":[{"text":"The dreamer kills the snake","kind":"action"}],\
"meaning":"Victory over an enemy","polarity":"good","flags":["violence"]}
{"clauses":[8],"symbol":"snake","symbol_ar":"حية","conditions":[{"text":"The snake bites the dreamer","kind":"action"},\
{"text":"The dreamer is in the dreamer's house","kind":"place"}],"meaning":"Harm befalling the dreamer","polarity":"bad","flags":[]}
{"clauses":[8],"symbol":"snake","symbol_ar":"حية","conditions":[{"text":"The snake is white","kind":"attribute"}],\
"meaning":"Weak enemies","polarity":"neutral","flags":[]}
A clause that opens with "if" (فإن، ومن رأى، وإن) always yields at least one condition."""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["rules"],
    "properties": {
        "rules": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["clauses", "symbol", "symbol_ar", "conditions", "meaning", "polarity", "flags"],
                "properties": {
                    "clauses": {"type": "array", "items": {"type": "integer"}},
                    "symbol": {"type": "string"},
                    "symbol_ar": {"type": "string"},
                    "conditions": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["text", "kind"],
                            "properties": {
                                "text": {"type": "string"},
                                "kind": {"type": "string", "enum": list(CONDITION_KINDS)},
                            },
                        },
                    },
                    "meaning": {"type": "string"},
                    "polarity": {"type": "string", "enum": list(POLARITIES)},
                    "flags": {"type": "array", "items": {"type": "string", "enum": list(CONTENT_FLAGS)}},
                },
            },
        }
    },
}

_IF = re.compile(r"^[\s(\-]*[وف]?(?:من|إن|ان|إذا|اذا|متى|لو)\s+(?:رأى|راى|رأت)?\s*(?:أنه\s|أن\s|كأنه\s|كأن\s)?(?P<rest>.*)", re.DOTALL)
_THEN = re.compile(r"\s(?:فإن\w*|فان\w*|فهو|فهي|فذلك|دل|دلت|يدل|تدل)\s")
_TASHKEEL = re.compile(r"[\u064B-\u0652\u0640]")
_FUNCTION_WORDS = frozenset(["ما", "وما", "فما", "بما", "لما", "مما", "كما", "هما", "لهما", "بهما", "منها", "منه", "فيه", "فيها", "عليه", "عليها", "هو", "هي"])
_NOT_SYMBOLS = {"", "dream", "dreamer", "he", "she", "it", "person", "vision", "meaning"}


@dataclass
class ExtractReport:
    windows: int = 0
    cached: int = 0
    rules: int = 0
    rejected: dict[str, int] = field(default_factory=dict)
    failed_windows: list[int] = field(default_factory=list)
    last_error: str = ""

    def reject(self, reason: str) -> None:
        self.rejected[reason] = self.rejected.get(reason, 0) + 1


def windows(clauses: list[Clause]) -> Iterator[tuple[list[Clause], list[Clause]]]:
    """(context, target) pairs covering every clause exactly once."""
    for i in range(0, len(clauses), WINDOW):
        yield clauses[max(0, i - CONTEXT) : i], clauses[i : i + WINDOW]


def build_prompt(title: str, context: list[Clause], target: list[Clause]) -> str:
    lines = [f"Book: {title}"]
    for label, group in (("CONTEXT", context), ("EXTRACT", target)):
        if not group:
            continue
        lines.append(f"\n{label}")
        heading = None
        for c in group:
            if c.heading != heading:
                heading = c.heading
                if heading:
                    lines.append(f"-- entry: {heading[:90]}")
            lines.append(f"[{c.index}] {c.text}")
    return "\n".join(lines)


def extract_window(
    client: LLMClient,
    *,
    book_id: str,
    title: str,
    context: list[Clause],
    target: list[Clause],
    model: str,
    cache_dir: Path | None = None,
    report: ExtractReport | None = None,
) -> list[Rule]:
    report = report if report is not None else ExtractReport()
    prompt = build_prompt(title, context, target)
    raw = cached_json(
        client, cache_dir, system=SYSTEM, user=prompt, schema=SCHEMA, name="rules", max_tokens=16000, model=model
    )
    return validate(raw, book_id=book_id, target=target, report=report)


def cached_json(client: LLMClient, cache_dir: Path | None, *, system: str, user: str, model: str, **ask) -> dict:
    """One answer, kept on disk so that an interrupted build never asks, or pays, twice."""
    key = hashlib.sha256(f"{model}|{system}|{user}".encode()).hexdigest()[:24]
    path = cache_dir / f"{key}.json" if cache_dir else None
    if path and path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    raw = client.chat_json(system=system, user=user, model=model, **ask)
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    return raw


def validate(raw: dict, *, book_id: str, target: list[Clause], report: ExtractReport) -> list[Rule]:
    by_index = {c.index: c for c in target}
    has_condition = {
        i for item in raw.get("rules") or [] if item.get("conditions") for i in item.get("clauses") or []
    }
    out: list[Rule] = []
    seen: set[str] = set()
    for item in raw.get("rules") or []:
        ids = sorted(set(item.get("clauses") or []))
        symbol = str(item.get("symbol") or "").strip().lower()
        meaning = str(item.get("meaning") or "").strip()
        if not ids or any(i not in by_index for i in ids):
            report.reject("clause outside the window")
            continue
        if ids[-1] - ids[0] + 1 != len(ids) or len(ids) > MAX_RULE_CLAUSES:
            report.reject("clauses not consecutive")
            continue
        if symbol in _NOT_SYMBOLS or not meaning:
            report.reject("no symbol or meaning")
            continue
        if re.match(r"if\b", meaning, re.IGNORECASE):
            report.reject("condition left in the meaning")  # it would be shown to everyone else too
            continue
        if not has_condition & set(ids) and states_condition(by_index[ids[0]].text):
            report.reject("condition lost")
            continue
        conditions = [
            Condition(text=c["text"].strip(), kind=c["kind"])
            for c in item.get("conditions") or []
            if c.get("text", "").strip()
        ]
        if not conditions and not names_symbol(
            " ".join(by_index[i].text for i in ids), str(item.get("symbol_ar") or "")
        ):
            report.reject("general meaning without its subject")
            continue
        if any(re.search(r"\b(these|those)\b", c.text, re.IGNORECASE) for c in conditions):
            # "Whoever sees one of THESE snakes" means a kind named earlier; alone it fits every snake.
            report.reject("refers to something named elsewhere")
            continue
        conditions = merge_alternatives(conditions, " ".join(by_index[i].text for i in ids))
        signature = "|".join([str(ids), symbol, meaning, *(c.text for c in conditions)])
        rule_id = f"{book_id}-{ids[0]}-{hashlib.sha1(signature.encode()).hexdigest()[:6]}"
        if rule_id in seen:
            report.reject("duplicate")
            continue
        seen.add(rule_id)
        out.append(
            Rule(
                rule_id=rule_id,
                book_id=book_id,
                page=by_index[ids[0]].page,
                quote=" ".join(by_index[i].text for i in ids),
                symbol=symbol,
                symbol_ar=str(item.get("symbol_ar") or "").strip(),
                conditions=conditions,
                meaning=meaning,
                polarity=item.get("polarity") or "neutral",
                flags=list(dict.fromkeys(item.get("flags") or [])),
            )
        )
    report.rules += len(out)
    return out


def names_symbol(clause: str, symbol_ar: str) -> bool:
    """True if the clause itself mentions the symbol, in any common singular or plural form.

    "And it is said he falls into calamity" continues the case before it. Read as a general meaning
    of "sea" it would be shown to everyone who dreams of the sea.
    """
    wanted = _TASHKEEL.sub("", symbol_ar).split()
    if not wanted:
        return False
    skeletons = set().union(*(_skeletons(f) for f in forms(tokens(wanted[0])[0]))) if tokens(wanted[0]) else set()
    return any(
        _skeletons(f) & skeletons
        for t in tokens(clause) if len(t) > 2 and t not in _FUNCTION_WORDS
        for f in forms(t) if len(f) > 1
    )


def _skeletons(word: str) -> set[str]:
    """Consonants only, so that broken plurals (كلب/كلاب, سن/أسنان, ميت/أموات) compare equal."""
    out = set()
    for stem in {word, re.sub(r"(?<=.)ات$", "", word)}:  # حيات is حية + ات, but the ت of أموات is a root letter
        bare = re.sub(r"[اويىءئؤةه]", "", stem)
        out.add(re.sub(r"(.)\1+", r"\1", bare) or stem)
    return out


def merge_alternatives(conditions: list[Condition], arabic: str) -> list[Condition]:
    """Undo "ear OR navel" written as two conditions, which would demand both at once.

    Only when the Arabic says "or" and the two sentences are the same but for a word or two.
    """
    unique = list({c.text.casefold(): c for c in conditions}.values())
    if not re.search(r"\sأو\s", arabic):
        return unique
    out: list[Condition] = []
    for cond in unique:
        words = cond.text.casefold().split()
        for i, kept in enumerate(out):
            other = kept.text.split(" or ")[0].casefold().split()
            if len(words) == len(other) and sum(a != b for a, b in zip(words, other, strict=True)) == 1:
                out[i] = kept.model_copy(update={"text": f"{kept.text} or {cond.text}"})
                break
        else:
            out.append(cond)
    return out


def states_condition(clause: str) -> bool:
    """True if the clause opens with an "if" that says more than "whoever sees X".

    Guards the worst extraction error: turning "if he KILLS the snake: victory" into
    "snake: victory", which would then be shown to someone whom the snake had bitten.
    """
    match = _IF.match(clause)
    if not match:
        return False
    protasis = _THEN.split(match.group("rest"), maxsplit=1)[0].split()
    saw = re.search(r"ر[أا][ىت]", clause[: match.start("rest")])
    return len(protasis) > 2 if saw and not re.search(r"أن|كأن", clause[: match.start("rest")]) else True


AUDITOR = """You check rules that someone extracted from a classical Arabic dream manual. For each rule you get \
the entry it stands in, the text before it for context, the Arabic it cites, and the rule in English. \
Decide whether the rule is faithful:
- wrong_subject: the symbol is not what the Arabic is talking about in this entry.
- lost_condition: the Arabic makes the meaning depend on something the rule leaves out, so the rule would be \
applied too widely.
- wrong_condition: a condition is mistranslated, invented, or has the roles reversed.
- wrong_meaning: the meaning is mistranslated, taken from a neighbouring rule, or makes no sense alone.
- ok: none of these. Awkward English alone is ok."""

AUDIT_VERDICTS = ("ok", "wrong_subject", "lost_condition", "wrong_condition", "wrong_meaning")
AUDIT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdicts"],
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["rule", "verdict"],
                "properties": {
                    "rule": {"type": "integer"},
                    "verdict": {"type": "string", "enum": list(AUDIT_VERDICTS)},
                },
            },
        }
    },
}


def audit(
    client: LLMClient, rules: list[Rule], clauses: list[Clause], *, model: str, workers: int = 12,
    cache_dir: Path | None = None,
) -> tuple[list[Rule], list[tuple[Rule, str]]]:
    """Second reading of every rule against its Arabic. Returns (kept, [(dropped, reason)])."""
    by_index = {c.index: c for c in clauses}

    def check(batch: list[Rule]) -> dict[int, str] | None:
        parts = []
        for n, r in enumerate(batch, 1):
            i = clause_index(r)
            before = " ".join(by_index[j].text for j in (i - 2, i - 1) if j in by_index)
            conds = "; ".join(c.text for c in r.conditions) or "(none)"
            parts.append(
                f"RULE {n}\nentry: {by_index[i].heading[:90]}\nbefore: {before[-300:]}\narabic: {r.quote}\n"
                f"symbol: {r.symbol}\nconditions: {conds}\nmeaning: {r.meaning}"
            )
        try:
            raw = cached_json(
                client, cache_dir, system=AUDITOR, user="\n\n".join(parts), schema=AUDIT_SCHEMA, name="audit",
                max_tokens=8000, model=model,
            )
        except LLMError as exc:
            log.error("A batch could not be checked: %s", exc)
            return None
        return {v["rule"]: v["verdict"] for v in raw.get("verdicts") or []}

    batches = [rules[i : i + AUDIT_BATCH] for i in range(0, len(rules), AUDIT_BATCH)]
    kept: list[Rule] = []
    dropped: list[tuple[Rule, str]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        answers = list(pool.map(check, batches))
    if missing := answers.count(None):  # what was checked is cached, so a rerun only asks for these
        raise LLMError(f"{missing} of {len(batches)} batches of rules were not checked")
    if answers:
        for batch, verdicts in zip(batches, answers, strict=True):
            for n, r in enumerate(batch, 1):
                # A rule the auditor skipped was not checked, so it is not kept either.
                verdict = verdicts.get(n, "not checked")
                if verdict == "ok":
                    kept.append(r)
                else:
                    dropped.append((r, verdict))
    return kept, dropped


def clause_index(rule: Rule) -> int:
    return int(rule.rule_id.rsplit("-", 2)[1])


def extract_book(
    client: LLMClient,
    clauses: list[Clause],
    *,
    book_id: str,
    title: str,
    model: str,
    cache_dir: Path | None = None,
    workers: int = 12,
    on_progress: Callable[[int, int], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> tuple[list[Rule], ExtractReport]:
    jobs = list(windows(clauses))
    report = ExtractReport(windows=len(jobs))
    results: dict[int, list[Rule]] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(
                extract_window, client, book_id=book_id, title=title, context=ctx, target=tgt,
                model=model, cache_dir=cache_dir, report=report,
            ): i
            for i, (ctx, tgt) in enumerate(jobs)
        }
        for done, future in enumerate(as_completed(futures), start=1):
            i = futures[future]
            try:
                results[i] = future.result()
            except LLMError as exc:
                report.failed_windows.append(i)
                report.last_error = str(exc)
            if on_progress:
                on_progress(done, len(jobs))
            if should_cancel and should_cancel():
                pool.shutdown(wait=False, cancel_futures=True)
                break
    return [r for i in sorted(results) for r in results[i]], report
