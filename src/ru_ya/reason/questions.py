"""Let the books choose the follow-up questions.

The open conditions of the surviving rules are grouped into questions. Each question is
scored by how much its answer is expected to change which rules apply, and only questions
that can change the reading are asked.
"""

from __future__ import annotations

import logging
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field

from ru_ya.llm.client import LLMClient, LLMError
from ru_ya.models.dream import UNSURE, DreamFact, DreamParse, FollowUpQuestion, QuestionOption
from ru_ya.reason.match import Match

log = logging.getLogger(__name__)

PER_ROUND = 3
MIN_GAIN = 0.35
MAX_CONDITIONS = 40
_NEVER_ASKED = {"sexual", "slavery", "sectarian"}
# Whom these books were written for. Someone who is one of these can say so in the dream or its context.
_ANOTHER_AGE = re.compile(
    r"\bdreamer (?:is|was|be) (?:an? |the )?(?:\w+ )?(?:prisoner|ruler|king|governor|prince)\b|"
    r"\b(?:slave|slavegirl|captive|concubine|eunuch|sultan|caliph|vizier)s?\b",
    re.IGNORECASE,
)

SYSTEM = """You write short follow-up questions that help someone recall details of their dream.

You get the facts already known and a numbered list of details that classical manuals care about but the \
dreamer has not mentioned. Group details that one natural question can settle, and write up to 6 questions.

- Ask neutrally and concretely. Never hint at what an answer would mean, and never suggest one is better.
- Do not ask about anything the facts already answer.
- Skip details that are intrusive or sexual, and never ask whether someone died.
- Ask only what people plausibly leave out of a dream they have just told: colour, size, number, where exactly, day or \
night, how it ended, whether they were afraid, who the person was. Fit the question to the scene they described.
- asks_about, for every question. Imagine the detail were true, and ask whether the dreamer would have told it unasked:
  "striking event": yes, they would. They were bitten, they ate or rode the animal, it spoke or flew, the house \
burned, the milk was a pig's. Such questions are thrown away, so do not spend one on them.
  "ordinary detail": no, people leave this out.
  "waking life": it is about who the dreamer is, not about the dream.
- Details about who the dreamer is (a traveller, a merchant, ill, unmarried) concern waking life. Ask them that way: \
"In your waking life, are you...?"
- Fewer good questions are better than six weak ones. Returning none is fine.
- options: 2 to 5 short, mutually exclusive answers, phrased as the dreamer would say them. Include an option for \
"none of these" when the listed details do not cover every possibility.
- satisfies: the numbers of the details that are TRUE if the dreamer picks this option. Use [] when none are.
- covers: every detail number the question settles; those not satisfied by the chosen option become false.
Do not add an "I don't remember" option; it is added automatically. Give both English and Arabic text."""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["questions"],
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["question_en", "question_ar", "asks_about", "covers", "options"],
                "properties": {
                    "question_en": {"type": "string"},
                    "question_ar": {"type": "string"},
                    "asks_about": {"type": "string", "enum": ["striking event", "ordinary detail", "waking life"]},
                    "covers": {"type": "array", "items": {"type": "integer"}},
                    "options": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["label_en", "label_ar", "satisfies"],
                            "properties": {
                                "label_en": {"type": "string"},
                                "label_ar": {"type": "string"},
                                "satisfies": {"type": "array", "items": {"type": "integer"}},
                            },
                        },
                    },
                },
            },
        }
    },
}


@dataclass
class Probe:
    """A question plus what each answer implies for the open conditions."""

    question: FollowUpQuestion
    covers: set[str]
    satisfies: dict[str, set[str]]  # option value -> condition texts made true
    asked: bool = False


@dataclass
class QuestionPlan:
    probes: list[Probe] = field(default_factory=list)

    def next_round(self, matches: list[Match]) -> list[FollowUpQuestion]:
        scored = [(gain(p, matches), p) for p in self.probes if not p.asked]
        best = sorted((s for s in scored if s[0] >= MIN_GAIN), key=lambda s: -s[0])[:PER_ROUND]
        for _, probe in best:
            probe.asked = True
        return [p.question for _, p in best]

    def find(self, slot: str) -> Probe | None:
        return next((p for p in self.probes if p.question.slot == slot), None)


def build_plan(matches: list[Match], parse: DreamParse, client: LLMClient | None) -> QuestionPlan:
    details = _open_details(matches)
    if not details or client is None or not client.enabled:
        return QuestionPlan()
    facts = "\n".join(f"- {f.text}" for f in parse.facts) or "- (none)"
    listing = "\n".join(f"{i}. {t}" for i, t in enumerate(details, 1))
    try:
        raw = client.chat_json(
            system=SYSTEM, user=f"KNOWN FACTS\n{facts}\n\nDETAILS\n{listing}",
            schema=SCHEMA, name="questions", max_tokens=8000,
        )
    except LLMError as exc:
        log.error("Follow-up questions unavailable: %s", exc)
        return QuestionPlan()
    return QuestionPlan(_validated(raw, details))


def _open_details(matches: list[Match]) -> list[str]:
    """Distinct unknown conditions, those closest to deciding a rule first."""
    weight: dict[str, float] = defaultdict(float)
    for m in matches:
        if m.verdict != "open" or m.one_dreamer or _NEVER_ASKED & set(m.rule.flags):
            continue
        unknown = m.unknown_indexes()
        if any(_ANOTHER_AGE.search(m.rule.conditions[i].text) for i in unknown):
            continue
        for i in unknown:
            weight[m.rule.conditions[i].text] += (2.0 if m.central else 1.0) * (1 + m.met) / len(unknown)
    return sorted(weight, key=lambda t: -weight[t])[:MAX_CONDITIONS]


def _validated(raw: dict, details: list[str]) -> list[Probe]:
    probes: list[Probe] = []
    for q in raw.get("questions") or []:
        if q.get("asks_about") == "striking event":  # they told the dream without it, so it did not happen
            continue
        covers = {details[i - 1] for i in q["covers"] if 1 <= i <= len(details)}
        options, satisfies = [], {}
        for n, opt in enumerate(q["options"], 1):
            value = f"o{n}"
            options.append(QuestionOption(value=value, label_en=opt["label_en"], label_ar=opt["label_ar"]))
            satisfies[value] = {details[i - 1] for i in opt["satisfies"] if 1 <= i <= len(details)}
            covers |= satisfies[value]
        if len(options) < 2 or not covers:
            continue
        options.append(QuestionOption(value=UNSURE, label_en="I don't remember", label_ar="لا أتذكر"))
        slot = f"q{len(probes) + 1}"
        probes.append(
            Probe(
                FollowUpQuestion(
                    slot=slot, prompt_en=q["question_en"], prompt_ar=q["question_ar"], options=options
                ),
                covers,
                satisfies,
            )
        )
    return probes


def gain(probe: Probe, matches: list[Match]) -> float:
    """Expected information (bits) about which open rules survive, weighted by relevance."""
    outcomes: dict[tuple[bool, ...], int] = defaultdict(int)
    touched = [
        m for m in matches
        if m.verdict == "open" and not m.one_dreamer and any(m.rule.conditions[i].text in probe.covers for i in m.unknown_indexes())
    ]
    if not touched:
        return 0.0
    for made_true in probe.satisfies.values():
        survives = tuple(
            all(
                m.rule.conditions[i].text not in probe.covers or m.rule.conditions[i].text in made_true
                for i in m.unknown_indexes()
            )
            for m in touched
        )
        outcomes[survives] += 1
    total = sum(outcomes.values())
    entropy = -sum((n / total) * math.log2(n / total) for n in outcomes.values())
    return entropy * (1.0 if any(m.central for m in touched) else 0.5)


def apply_answer(probe: Probe, value: str, matches: list[Match], parse: DreamParse) -> bool:
    """Resolve conditions from a chosen option. Returns False if `value` is free text."""
    if value == UNSURE:
        return True
    option = next((o for o in probe.question.options if o.value == value), None)
    if option is None:
        return False
    fact = record_answer(parse, probe.question.prompt_en, option.label_en)
    for m in matches:
        for i in m.unknown_indexes():
            text = m.rule.conditions[i].text
            if text in probe.covers:
                m.statuses[i] = "met" if text in probe.satisfies[value] else "contradicted"
                m.evidence[i] = fact.fact_id
    return True


def record_answer(parse: DreamParse, question: str, answer: str) -> DreamFact:
    fact = DreamFact(
        fact_id=f"F{len(parse.facts) + 1}", text=f"Asked “{question}”, the dreamer answered: {answer}",
        origin="answer", quote=f"{question} {answer}",
    )
    parse.facts.append(fact)
    return fact
