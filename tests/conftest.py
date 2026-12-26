"""Fixtures: a handful of real rules, and a scripted stand-in for the language model.

These tests prove the reasoning around the model. How well a real model parses and judges
is measured separately, by scripts/evaluate.py.
"""

from __future__ import annotations

import pytest

from ru_ya.knowledge.rules import Condition, Rule
from ru_ya.knowledge.store import RuleStore
from ru_ya.knowledge.witness import assign_witnesses
from ru_ya.llm.client import LLMError
from ru_ya.models.dream import Questionnaire


def rule(rule_id: str, quote: str, meaning: str, polarity: str, *conditions: str, **kw) -> Rule:
    return Rule(
        rule_id=rule_id, book_id=rule_id.split("-")[0], page="1/1", quote=quote,
        symbol=kw.pop("symbol", "snake"), symbol_ar=kw.pop("symbol_ar", "حية"),
        conditions=[Condition(text=c, kind="action") for c in conditions],
        meaning=meaning, polarity=polarity, **kw,
    )


KILLS, BITES, BED = "The dreamer kills the snake", "The snake bites the dreamer", "The snake is on the dreamer's bed"
WHITE = "The snake is white"

RULES = [
    rule("shahin-1", "ومن رأى أنه قتل حية فإنه يظفر بعدوه", "Victory over an enemy", "good", KILLS),
    rule("shahin-2", "ومن رأى أن حية لدغته فإنه يؤول بحصول مكروه من عدوه", "Harm from an enemy", "bad", BITES),
    rule("nabulsi-1", "ومن رأى أن قتل حية على فراشه ماتت امرأته", "The death of his wife", "bad", KILLS, BED, flags=["death"]),
    rule("sirin-1", "فمن رأى أنه قتل حية على فراشه ماتت امرأته", "The death of his wife", "bad", KILLS, BED, flags=["death"]),
    rule("shahin-3", "من رأى حية بيضاء فرفعها فإنه يؤول بحصول مرتبة", "Attaining rank", "good", WHITE),
]


@pytest.fixture
def store() -> RuleStore:
    return RuleStore(assign_witnesses(RULES))


@pytest.fixture
def questionnaire() -> Questionnaire:
    return Questionnaire(
        dreamer_state="neutral", dream_time="unknown", repetition="once", waking_emotion="calm"
    )


class FakeLLM:
    """Answers each named call with a dict, or with a function of the user prompt."""

    enabled = True

    def __init__(self, **answers) -> None:
        self.answers = answers
        self.calls: list[tuple[str, str]] = []

    def chat_json(self, *, system, user, schema, name, **_):
        self.calls.append((name, user))
        answer = self.answers.get(name) or (self.answers.get("conditions") if name == "confirm" else None)
        if answer is None:
            raise LLMError(f"no scripted answer for {name}")
        return answer(user) if callable(answer) else answer


@pytest.fixture
def fake_llm():
    return FakeLLM


def dream_json(symbols=(), facts=(), absent=(), **kw) -> dict:
    return {
        "symbols": [
            {"symbol": s, "symbol_ar": ar, "also": [], "quote": q, "central": True} for s, ar, q in symbols
        ],
        "facts": [{"text": t, "quote": q} for t, q in facts],
        "absent": list(absent),
        "requests": [], "mirrors_waking_life": False, "is_dream": True, **kw,
    }


def judge_by(table: dict[str, tuple[str, str]]):
    """A judge that settles conditions from {condition text: (status, fact id)}; others stay unknown."""

    def answer(user: str) -> dict:
        results, current = [], ""
        for line in user.split("RULES", 1)[1].splitlines():
            head = line.strip().split(" ", 1)
            if head[0].startswith("R") and head[0][1:].isdigit():
                current = head[0]
            elif head[0].rstrip(".").isdigit():
                status, fact = table.get(head[1], ("unknown", ""))
                results.append({"rule": current, "condition": int(head[0][:-1]), "status": status, "fact": fact})
        return {"results": results}

    return answer
