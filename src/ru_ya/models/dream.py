from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

DreamerState = Literal["wudu", "grief", "illness", "anxiety", "pregnancy", "neutral", "other"]
DreamTime = Literal["last_third_night", "after_fajr", "nap", "other_night", "unknown"]
Repetition = Literal["once", "recurring", "same_theme"]
WakingEmotion = Literal["fear", "joy", "confusion", "calm", "distress", "other"]
RequestKind = Literal["religious_ruling", "medical_advice", "life_decision", "self_harm"]

UNSURE = "unsure"


class Questionnaire(BaseModel):
    dreamer_state: DreamerState
    dream_time: DreamTime
    repetition: Repetition
    waking_emotion: WakingEmotion
    locale_context: str | None = Field(default=None, max_length=500)


class DreamSymbol(BaseModel):
    """Something that appeared in the dream, tied to the user's own words."""

    symbol: str
    symbol_ar: str = ""
    also: list[str] = Field(default_factory=list)  # broader or synonymous names to look up
    quote: str
    central: bool = True

    @property
    def names(self) -> list[str]:
        return [n for n in (self.symbol, self.symbol_ar, *self.also) if n]


class DreamFact(BaseModel):
    """One atomic statement about the dream or the dreamer."""

    fact_id: str
    text: str
    origin: Literal["narrative", "questionnaire", "answer"] = "narrative"
    quote: str = ""


class DreamParse(BaseModel):
    symbols: list[DreamSymbol] = Field(default_factory=list)
    facts: list[DreamFact] = Field(default_factory=list)
    absent: list[str] = Field(default_factory=list)  # things the user said were NOT there
    requests: list[RequestKind] = Field(default_factory=list)
    mirrors_waking_life: bool = False
    is_dream: bool = True
    degraded: bool = False  # keyword-only parse, used when the language model is unavailable


class QuestionOption(BaseModel):
    value: str
    label_en: str
    label_ar: str = ""


class FollowUpQuestion(BaseModel):
    slot: str
    prompt_en: str
    prompt_ar: str = ""
    options: list[QuestionOption] = Field(default_factory=list)


class DreamSubmit(BaseModel):
    narrative: str = Field(min_length=1, max_length=8000)


class FollowUpAnswers(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict)
