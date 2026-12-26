from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ConditionResult(BaseModel):
    text: str
    status: Literal["met", "contradicted", "unknown"]
    because: str | None = None  # the dreamer's own words, or the answer they gave


class Citation(BaseModel):
    """One rule from one book, with the exact Arabic it was taken from."""

    rule_id: str
    symbol: str
    meaning: str
    conditions: list[ConditionResult] = Field(default_factory=list)
    polarity: Literal["good", "bad", "mixed", "neutral"] = "neutral"
    quote: str
    quote_en: str | None = None
    machine_translated: bool = False
    evidence: str | None = None  # the verse the scholar cites
    locator: str | None = None  # "vol. 12, p. 220", or the verse or hadith number
    edition: str | None = None
    url: str | None = None  # the verse or hadith online
    title: str
    title_en: str
    genre: str = "dream manual"
    author_en: str
    reliability_tier: int
    school: str = "unverified"
    school_label: str = ""
    reported_from: str | None = None  # whom the book is quoting
    one_dreamer: bool = False  # an answer once given to one person: listed, but the reading never rests on it
    author_note: str | None = None
    attribution_note: str | None = None
    caution: str | None = None
    grave: bool = False  # foretells death or illness: shown only if the reader chooses to open it


class SymbolReading(BaseModel):
    symbol: str
    user_quote: str
    central: bool = True
    applies: list[Citation] = Field(default_factory=list)  # every condition met
    general: list[Citation] = Field(default_factory=list)  # the book states no condition
    open: list[Citation] = Field(default_factory=list)  # would apply if a missing detail were true
    independent_sources: int = 0
    agreement: Literal["agree", "differ", "single", "none"] = "none"


class OverviewSentence(BaseModel):
    text: str
    rule_ids: list[str]


class Narration(BaseModel):
    narration_id: str
    reference: str
    grade: str
    text_ar: str
    text_en: str


class NatureIndicator(BaseModel):
    points_to: Literal["glad_tidings", "disliked_dream", "own_thoughts"]
    because: str
    narration_id: str


class Nature(BaseModel):
    label: Literal["glad_tidings", "disliked_dream", "own_thoughts", "uncertain"] = "uncertain"
    indicators: list[NatureIndicator] = Field(default_factory=list)


class Strength(BaseModel):
    """Three separate ratings. Deliberately no single percentage: none has been calibrated."""

    match: Literal["strong", "partial", "weak", "none"] = "none"
    agreement: Literal["agree", "differ", "single", "none"] = "none"
    independent_sources: int = 0
    detail: Literal["complete", "partial", "sparse"] = "sparse"


class ConclusionPayload(BaseModel):
    abstained: bool = False
    refused: bool = False
    degraded: bool = False
    message: str | None = None
    notices: list[str] = Field(default_factory=list)
    overview: list[OverviewSentence] = Field(default_factory=list)
    readings: list[SymbolReading] = Field(default_factory=list)
    unmatched: list[str] = Field(default_factory=list)
    nature: Nature = Field(default_factory=Nature)
    adab: OverviewSentence | None = None
    narrations: list[Narration] = Field(default_factory=list)
    strength: Strength = Field(default_factory=Strength)
