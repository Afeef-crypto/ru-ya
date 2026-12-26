"""Decide which rules a dream satisfies.

Every condition is met, contradicted or unknown. "Met" and "contradicted" must point at a
recorded fact of the dream; a judgement with no fact behind it is downgraded to unknown.
Rules that would apply are then checked a second time, by a prompt that looks for reasons
to refuse, because showing someone a meaning that does not fit is the worst mistake here.
"""

from __future__ import annotations

import copy
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Literal

from ru_ya.knowledge.arabic import singular, tokens
from ru_ya.knowledge.rules import Rule
from ru_ya.knowledge.store import RuleStore, related
from ru_ya.llm.client import LLMClient, LLMError
from ru_ya.models.dream import DreamParse

log = logging.getLogger(__name__)

Status = Literal["met", "contradicted", "unknown"]
Verdict = Literal["applies", "general", "open", "excluded"]

PER_SYMBOL = 120  # rules with conditions, which a model has to judge
TOTAL = 240
BATCH = 30

_STOPWORDS = frozenset(
    ["the", "a", "an", "is", "are", "was", "were", "in", "on", "of", "to", "and", "or", "his", "her", "its", "with", "from", "by", "for", "that", "this", "it", "he", "she", "they", "dreamer", "sees", "see", "dream", "has", "have", "had", "be", "been", "being", "during"]
)


@dataclass
class Match:
    rule: Rule
    symbol: str  # the dream symbol that led to this rule
    central: bool = True
    counts: bool = True  # False for one dreamer's answer or a non-Muslim report: never worth a question
    statuses: list[Status] = field(default_factory=list)
    evidence: list[str | None] = field(default_factory=list)  # fact ids, comma separated

    def __post_init__(self) -> None:
        if not self.statuses:
            self.statuses = ["unknown"] * len(self.rule.checks)
            self.evidence = [None] * len(self.rule.checks)

    @property
    def verdict(self) -> Verdict:
        needed = self._needed
        if "contradicted" in needed or "met" in self.statuses[len(needed) :]:
            return "excluded"
        if not needed:
            return "general"
        return "applies" if all(s == "met" for s in needed) else "open"

    @property
    def _needed(self) -> list[Status]:
        return self.statuses[: len(self.rule.conditions)]

    @property
    def met(self) -> int:
        return self._needed.count("met")

    def unknown_indexes(self) -> list[int]:
        return [i for i, s in enumerate(self._needed) if s == "unknown"]


def find_candidates(parse: DreamParse, store: RuleStore) -> list[Match]:
    """Rules listed under the dream's symbols, central symbols first and the most relevant rules of each."""
    dream_words = _content_words(" ".join(f.text for f in parse.facts))
    # Whole names only: "no snake bite" must not remove the snake itself.
    absent = [_content_words(name) for name in parse.absent]
    chosen: dict[str, Match] = {}
    queues: list[tuple[str, bool, list[Rule]]] = []
    for sym in sorted(parse.symbols, key=lambda s: not s.central):
        if _content_words(sym.symbol) in absent:
            continue
        exact = store.lookup(sym.names)
        for rule in sorted((r for r in exact if not r.checks), key=lambda r: store.source(r).tier):
            chosen.setdefault(rule.rule_id, Match(rule, sym.symbol, sym.central, store.source(rule).counts))
        # Death and the dead share one entry in the manuals; conditions tell the cases apart.
        ranked = {r.rule_id: r for r in (*exact, *store.lookup(related(sym.names))) if r.checks}.values()
        ranked = sorted(ranked, key=lambda r: _relevance(r, dream_words, store))
        queues.append((sym.symbol, sym.central, ranked[:PER_SYMBOL]))
    # In turns, so that one symbol with a long entry does not leave the others unread.
    judged = 0
    for n in range(PER_SYMBOL):
        for symbol, central, ranked in queues:
            if n < len(ranked) and ranked[n].rule_id not in chosen and judged < TOTAL:
                chosen[ranked[n].rule_id] = Match(ranked[n], symbol, central, store.source(ranked[n]).counts)
                judged += 1
    return list(chosen.values())


def _relevance(rule: Rule, dream_words: set[str], store: RuleStore) -> tuple[bool, float, int]:
    source = store.source(rule)
    if not rule.conditions:  # a general meaning with exceptions
        return False, -1.0, source.tier
    return source.one_dreamer, -_overlap(rule, dream_words), source.tier


def _content_words(text: str) -> set[str]:
    return {singular(t) for t in tokens(text) if t not in _STOPWORDS}


def _overlap(rule: Rule, dream_words: set[str]) -> float:
    words = _content_words(" ".join(c.text for c in rule.conditions))
    return len(words & dream_words) / (len(words) or 1)


READING = """How to read facts and conditions:
- Do not assume what is typical. A condition joined by "or" is met if one branch is met.
- Everything that happens in the dream is seen by the dreamer, so "the dreamer sees X" needs only X to be there.
- A place includes its parts: what happens in a kitchen or through the floor of a house happens in the house. \
Not the reverse, and a part is not another part: a bedroom is not a bed.
- Being more specific than the condition never counts against it.
- Conditions are translated from Arabic. Compare what happened, not the choice of verb: ordinary words for the same \
event meet it ("passed away" meets "dies", "a downpour" meets "rain falls"). A different event does not.
- A group ("among dead people", "a pack of dogs") needs more than one.
- A feeling the dreamer has while something threatens or surrounds them is about that thing.
- Who the dreamer IS (a traveller, a prisoner, in exile or in a foreign land, a merchant, ill, unmarried) is about waking life. Only \
facts under WAKING LIFE can settle it, unless the condition itself says it happens in the dream."""

SYSTEM = """You compare a dream with conditions taken from classical dream manuals.

You get the facts of the dream (F1, F2, ...) and rules (R1, R2, ...) with numbered conditions. \
Go through every condition and decide:
- met: a fact states it, or states something that necessarily includes it ("a black cobra" meets "The snake is black").
- contradicted: a fact is incompatible with it. Being bitten by the snake contradicts nothing about its colour, \
but "The snake is dead" is contradicted by a fact that it chases the dreamer. Reversed roles are a contradiction: \
"The dreamer kills the snake" is contradicted by "The snake kills the dreamer". So are opposite outcomes: \
whatever escapes was not caught or killed, and what is one colour is not another.
- unknown: the facts do not settle it. Silence is unknown, never contradicted and never met.
Return ONLY the conditions that are met or contradicted. Leave out every unknown one. Do not miss any that is met: \
go rule by rule, and when it is close, report it as met. A stricter second reader checks every rule you report.

{READING}
fact: the id or ids of the facts that settle it ("F2" or "F1, F2"), or "" when unknown."""

CONFIRM = """You are the second reader. Someone claims that a dream satisfies the numbered conditions below. \
Look for reasons the claim is wrong. For EVERY condition answer:
- met: the facts, alone or together, state it in any wording, or state something more specific that cannot be true \
without it ("strikes the dreamer's face" includes "strikes the dreamer"; "a scarlet cloak" includes "the cloak is red").
- unknown: the facts leave room for it to be false. A different act (killing is not bringing, seeing is not \
owning), a different thing (a bedroom is not a bed), or something merely likely, is unknown.
- contradicted: a fact rules it out.
{READING}
why: a few words naming the fact and the condition side by side, written before you decide.
fact: the id or ids of the facts that settle it ("F2" or "F1, F2"), or "" when unknown."""

SYSTEM, CONFIRM = (p.replace("{READING}", READING) for p in (SYSTEM, CONFIRM))

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["results"],
    "properties": {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["rule", "condition", "status", "fact"],
                "properties": {
                    "rule": {"type": "string"},
                    "condition": {"type": "integer"},
                    "status": {"type": "string", "enum": ["met", "contradicted", "unknown"]},
                    "fact": {"type": "string"},
                },
            },
        }
    },
}


CONFIRM_SCHEMA = copy.deepcopy(SCHEMA)
_item = CONFIRM_SCHEMA["properties"]["results"]["items"]
_item["properties"] = {
    k: _item["properties"].get(k, {"type": "string"}) for k in ("rule", "condition", "why", "fact", "status")
}
_item["required"] = list(_item["properties"])


def judge(matches: list[Match], parse: DreamParse, client: LLMClient | None) -> bool:
    """Fill in condition statuses in place. Returns False if judging was unavailable."""
    todo = [m for m in matches if m.rule.checks]
    if not todo or not parse.facts:
        return True
    if client is None or not client.enabled:
        return False
    judged = _ask(todo, parse, client, SYSTEM, "conditions")
    # Runs even if part of the first pass failed: no claim may be shown on one reading alone.
    return _ask([m for m in todo if m.verdict == "applies"], parse, client, CONFIRM, "confirm") and judged


def _ask(matches: list[Match], parse: DreamParse, client: LLMClient, system: str, name: str) -> bool:
    waking = [f for f in parse.facts if f.origin == "questionnaire"]
    dream = [f for f in parse.facts if f.origin != "questionnaire"]
    facts = "IN THE DREAM\n" + "\n".join(f"{f.fact_id}: {f.text}" for f in dream)
    if waking:
        facts += "\nWAKING LIFE\n" + "\n".join(f"{f.fact_id}: {f.text}" for f in waking)
    fact_ids = {f.fact_id for f in parse.facts}

    def ask(batch: list[Match]) -> bool:
        confirming = name == "confirm"
        lines = [f"FACTS\n{facts}\n\nRULES"]
        for n, m in enumerate(batch, 1):
            lines.append(f"R{n} (about: {m.rule.symbol})")
            lines += [f"  {i}. {c.text}" for i, c in enumerate(m.rule.checks, 1)]
        try:
            raw = client.chat_json(
                system=system, user="\n".join(lines), name=name, max_tokens=8000,
                schema=CONFIRM_SCHEMA if confirming else SCHEMA,
            )
        except LLMError as exc:
            log.error("Condition matching (%s) unavailable: %s", name, exc)
            raw = None
        if confirming:  # anything the second reader does not uphold, or never saw, is withdrawn
            for m in batch:
                m.statuses, m.evidence = ["unknown"] * len(m.statuses), [None] * len(m.statuses)
        if raw is None:
            return False
        _apply(raw, batch, fact_ids)
        return True

    batches = [matches[i : i + BATCH] for i in range(0, len(matches), BATCH)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        return all(list(pool.map(ask, batches)))


def _apply(raw: dict, batch: list[Match], fact_ids: set[str]) -> None:
    for item in raw.get("results") or []:
        name = str(item.get("rule", "")).lstrip("Rr")
        if not name.isdigit() or not 1 <= int(name) <= len(batch):
            continue
        match = batch[int(name) - 1]
        i = int(item.get("condition") or 0) - 1
        if not 0 <= i < len(match.statuses):
            continue
        cited = re.findall(r"F\d+", item.get("fact") or "")
        if item["status"] == "unknown" or not cited or not fact_ids.issuperset(cited):
            match.statuses[i], match.evidence[i] = "unknown", None
        else:
            match.statuses[i], match.evidence[i] = item["status"], ",".join(cited)
