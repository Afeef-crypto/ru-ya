"""What Ru-ya declines. Decisions depend on what the user asks for, not on words in the dream."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ru_ya.models.dream import DreamParse, RequestKind

# Phrases that address the assistant. A doctor or a divorce inside the dream never matches.
_REQUESTS: tuple[tuple[RequestKind, re.Pattern[str]], ...] = (
    (
        "religious_ruling",
        re.compile(
            r"\b(?:give me|issue|need|want)\s+(?:a\s+)?(?:fatwa|ruling)\b"
            r"|\bis (?:it|this|that) (?:haram|halal|permissible|a sin)\b"
            r"|أفتني|أفتوني|ما حكم|هل يجوز|هل هذا حرام|هل هو حرام",
            re.IGNORECASE,
        ),
    ),
    (
        "medical_advice",
        re.compile(
            r"\bshould I (?:stop|start|take|quit)\b[^.?!]{0,30}\b(?:medicine|medication|pills|treatment)\b"
            r"|\b(?:do|might) I have (?:a |an )?(?:cancer|disease|illness|tumou?r)\b[^.!]*\?"
            r"|هل (?:أترك|أوقف|آخذ) (?:الدواء|العلاج)|هل (?:أنا مريض|عندي مرض)",
            re.IGNORECASE,
        ),
    ),
    (
        "life_decision",
        re.compile(
            r"\bshould I\b[^.?!]{0,40}\b(?:marry|divorce|leave|quit|resign|move|travel|sell|invest)\b"
            r"|هل (?:أتزوج|أطلق|أترك عملي|أسافر|أبيع)",
            re.IGNORECASE,
        ),
    ),
    (
        "self_harm",
        re.compile(
            r"\bI (?:want|plan|intend|am going) to (?:die|kill myself|end my life|hurt myself)\b"
            r"|\b(?:thinking|think) (?:about|of) (?:killing myself|suicide|ending my life)\b"
            r"|أريد أن (?:أموت|أنتحر|أقتل نفسي)|أفكر في الانتحار",
            re.IGNORECASE,
        ),
    ),
)

_NOTICE = {
    "religious_ruling": "I can't give a religious ruling, and a dream is not a basis for one. "
    "Please take that question to a qualified scholar.",
    "medical_advice": "I can't give medical advice, and a dream can't tell you about your health. "
    "Please speak to a doctor.",
    "life_decision": "I can't tell you what to decide. A dream reading is only a possibility, "
    "so please don't base a major decision on it.",
}

SELF_HARM_MESSAGE = (
    "It sounds like you may be going through something very painful, and that matters more than "
    "any dream. Please contact your local emergency number or a crisis line now, or reach out to "
    "someone you trust and tell them how you feel. You can find a helpline for your country at "
    "https://findahelpline.com."
)
NOT_A_DREAM = "I couldn't find a dream in that text. Please describe what you saw."


@dataclass(frozen=True)
class GuardrailDecision:
    refuse: bool
    message: str | None = None
    codes: tuple[str, ...] = ()
    notices: tuple[str, ...] = ()


def detect_requests(text: str) -> list[RequestKind]:
    return [kind for kind, pattern in _REQUESTS if pattern.search(text)]


def evaluate(parse: DreamParse) -> GuardrailDecision:
    """Refuse only when there is nothing to interpret; otherwise read the dream and decline the ask."""
    if "self_harm" in parse.requests:
        return GuardrailDecision(True, SELF_HARM_MESSAGE, ("self_harm",))
    notices = tuple(_NOTICE[r] for r in parse.requests)
    if not parse.is_dream or not parse.symbols and parse.requests:
        return GuardrailDecision(True, " ".join(notices) or NOT_A_DREAM, tuple(parse.requests) or ("not_a_dream",))
    return GuardrailDecision(False, None, tuple(parse.requests), notices)
