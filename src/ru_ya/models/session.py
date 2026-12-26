from __future__ import annotations

from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, Field

from ru_ya.models.dream import FollowUpQuestion


class SessionState(str, Enum):
    CREATED = "created"
    QUESTIONNAIRE_COMPLETE = "questionnaire_complete"
    AWAITING_FOLLOWUPS = "awaiting_followups"
    READY_TO_CONCLUDE = "ready_to_conclude"
    CONCLUDED = "concluded"
    REFUSED = "refused"


class SessionCreate(BaseModel):
    language: str = Field(default="en", pattern="^(ar|en)$")


class SessionSnapshot(BaseModel):
    id: UUID
    state: SessionState
    language: str
    understood: list[str] = Field(default_factory=list)
    follow_up_round: int = 0
    pending_follow_ups: list[FollowUpQuestion] = Field(default_factory=list)
    expires_at: datetime
