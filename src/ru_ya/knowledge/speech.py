"""Give every rule the words of the one who said them.

These books string voices together: "...he gains wealth. And the Christians said:" closes one sentence and opens the
next. Quoted as it stands, the author would be credited with the Christians' reading and they with his.
"""

from __future__ import annotations

import re
from pathlib import Path

from ru_ya.ingest.normalize import normalize_arabic
from ru_ya.knowledge.extract import cached_json, clause_index
from ru_ya.knowledge.rules import Rule
from ru_ya.knowledge.scholars import SPEAKERS
from ru_ya.knowledge.segment import Clause
from ru_ya.llm.client import LLMClient

BATCH = 25
_VOICE = re.compile(rf"(?:^|(?<=\s))[وف]?(?:قالت?|زعمت?)\s+(?:{'|'.join(p for p, _, _ in SPEAKERS)})(?=[\s:,.،)]|$)\s*:?")
# "...pearls are joy. And among the dreams interpreted: a man came to Ibn Sirin": a story, not part of the rule.
_STORY = re.compile(
    r"(?:^|(?<=\s))(?:و?من الر[ؤو]يا المعبره(?: حكايه)?(?: ان ابن سيرين اتاه)?|(?:و?حكايه )?ان ابن سيرين اتاه|(?:لما |و)?(?:روي|حكي) عن ابن سيرين|[وف]?اتي ابن سيرين|[وف]?اتي رجل ابن سيرين)\s"
)
_CONTINUES = re.compile(r"^[وف]?(?:لو|ان كان|ان كانت|ان لم|اذا كان|كذلك)\s")
_DANGLING = re.compile(r"[\s:،,(]*(?:\sو?قيل|\sو?قالوا|\sحكاية)?[\s:،,(]*$")

SYSTEM = """Each item has one rule from an Arabic dream book, in English, and the passage it was taken from, cut into \
lettered parts spoken by different people. Say which part states the rule. If several do, choose the earliest."""
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["answers"],
    "properties": {"answers": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["item", "part"],
        "properties": {"item": {"type": "integer"}, "part": {"type": "string", "enum": list("ABCDEFGH")}},
    }}},
}


def parts(text: str) -> list[tuple[str, str]]:
    """The passage cut where the voice changes: (words that introduce the speaker or "", what is said)."""
    words = text.split()
    plain, starts = "", []  # the normalised text, and where each word begins in it
    for word in words:
        starts.append(len(plain))
        plain += normalize_arabic(word) + " "

    def word_at(offset: int) -> int:
        return next((i for i, s in enumerate(starts) if s >= offset), len(words))

    voices = [(word_at(m.start()), word_at(m.end())) for m in _VOICE.finditer(plain)]
    stories = [(word_at(m.start()),) * 2 for m in _STORY.finditer(plain)]
    cuts = [(0, 0), *sorted(voices + stories)]
    out = []
    for n, (start, spoken) in enumerate(cuts):
        end = cuts[n + 1][0] if n + 1 < len(cuts) else len(words)
        out.append((" ".join(words[start:spoken]), " ".join(words[spoken:end])))
    return out


def voices(clauses: list[Clause]) -> dict[int, list[tuple[str, str]]]:
    """Parts of every clause, an introduction being carried over to the clause it introduces."""
    out: dict[int, list[tuple[str, str]]] = {}
    speaking, waiting = "", False
    for clause in clauses:
        cut = parts(clause.text)
        carried = speaking if waiting or _CONTINUES.match(normalize_arabic(clause.text)) else ""
        cut[0] = (carried, cut[0][1])
        speaking, waiting = cut[-1][0], not cut[-1][1]
        out[clause.index] = [(who, said) for who, said in cut if len(said.split()) > 1]
    return out


def separate(
    rules: list[Rule], clauses: list[Clause], client: LLMClient, *, model: str, cache_dir: Path | None = None
) -> list[Rule]:
    """Cut each rule's quotation down to the part of the passage that states it."""
    said = voices(clauses)
    by_index = {c.index: c for c in clauses}
    choices: dict[str, list[str]] = {}
    pages: dict[str, list[str | None]] = {}  # where each choice begins, which may be a page later than the passage
    for rule in rules:
        first, passage, merged, begins = clause_index(rule), "", [], []
        for i in range(first, first + 5):  # a rule cites up to five clauses, whose texts were joined by a space
            clause = by_index.get(i)
            if clause is None or not rule.quote.startswith(f"{passage} {clause.text}".strip()):
                break
            passage = f"{passage} {clause.text}".strip()
            for who, words in said[i]:
                if merged and merged[-1][0] == who and not _STORY.match(normalize_arabic(words) + " "):
                    merged[-1] = (who, f"{merged[-1][1]} {words}")
                else:
                    merged.append((who, words))
                    begins.append(clause.page_of(f"{who} {words}" if who and who in clause.text else words))
        choices[rule.rule_id] = [_DANGLING.sub("", f"{who} {words}".strip()) for who, words in merged]
        pages[rule.rule_id] = begins
    unsure = [r for r in rules if len(choices[r.rule_id]) > 1]
    chosen: dict[str, int] = {}
    for n in range(0, len(unsure), BATCH):
        batch = unsure[n : n + BATCH]
        user = "\n\n".join(
            f"ITEM {i}\nrule: {r.symbol}; {'; '.join(c.text for c in r.conditions) or 'in general'} -> {r.meaning}\n"
            + "\n".join(f"{letter}: {p}" for letter, p in zip("ABCDEFGH", choices[r.rule_id], strict=False))
            for i, r in enumerate(batch, 1)
        )
        raw = cached_json(client, cache_dir, system=SYSTEM, user=user, schema=SCHEMA, name="speaker",
                          max_tokens=3000, model=model)
        for a in raw.get("answers") or []:
            if 1 <= a["item"] <= len(batch):
                chosen[batch[a["item"] - 1].rule_id] = "ABCDEFGH".index(a["part"])
    out = []
    for rule in rules:
        options = choices[rule.rule_id]
        pick = chosen.get(rule.rule_id, 0)
        if pick < len(options):
            rule = rule.model_copy(update={"quote": options[pick], "page": pages[rule.rule_id][pick]})
        out.append(rule)
    return out
