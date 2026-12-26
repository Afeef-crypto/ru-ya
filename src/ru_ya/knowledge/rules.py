"""The rule model: what must be true of a dream, and what a book then says it means."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

ConditionKind = Literal["action", "attribute", "place", "time", "dreamer", "emotion", "other"]
Polarity = Literal["good", "bad", "mixed", "neutral"]
ContentFlag = Literal["death", "sexual", "slavery", "sectarian", "violence", "illness"]

CONDITION_KINDS = ("action", "attribute", "place", "time", "dreamer", "emotion", "other")
POLARITIES = ("good", "bad", "mixed", "neutral")
CONTENT_FLAGS = ("death", "sexual", "slavery", "sectarian", "violence", "illness")


class Condition(BaseModel):
    text: str
    kind: ConditionKind = "other"


class Rule(BaseModel):
    rule_id: str
    book_id: str
    page: str | None = None
    quote: str
    symbol: str
    symbol_ar: str
    also: list[str] = Field(default_factory=list)  # other names of the same entry, English or Arabic
    conditions: list[Condition] = Field(default_factory=list)
    # Circumstances that take the meaning away: fire means trial because it ruins what it touches, so not when it warms.
    unless: list[Condition] = Field(default_factory=list)
    meaning: str
    polarity: Polarity = "neutral"
    flags: list[ContentFlag] = Field(default_factory=list)
    evidence: str | None = None  # the verse a scholar cites for this meaning
    quote_en: str | None = None  # the quotation in English
    machine_translated: bool = False  # else quote_en is a published translation
    # Rules sharing a witness_id repeat the same transmitted text across books.
    witness_id: str | None = None

    @property
    def checks(self) -> list[Condition]:
        """Everything to be judged against a dream, the exceptions last."""
        return [*self.conditions, *self.unless]

    @property
    def grave(self) -> bool:
        return self.polarity in ("bad", "mixed") and bool({"death", "illness"} & set(self.flags))


def write_rules(path: Path, rules: list[Rule]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as fh:
        for rule in rules:
            fh.write(rule.model_dump_json() + "\n")
    tmp.replace(path)


def read_rules(path: Path) -> list[Rule]:
    with path.open(encoding="utf-8") as fh:
        return [Rule.model_validate(json.loads(line)) for line in fh if line.strip()]
