"""One dream session, from questionnaire to reading. Sessions live in memory and expire."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from ru_ya.guardrails.policy import evaluate
from ru_ya.knowledge.store import RuleStore
from ru_ya.llm.client import LLMClient
from ru_ya.models.conclusion import ConclusionPayload
from ru_ya.models.dream import (
    DreamParse,
    DreamSubmit,
    FollowUpAnswers,
    FollowUpQuestion,
    Questionnaire,
)
from ru_ya.models.session import SessionCreate, SessionSnapshot, SessionState
from ru_ya.parser.dream_parser import parse_dream
from ru_ya.reason.match import Match, find_candidates, judge
from ru_ya.reason.questions import QuestionPlan, apply_answer, build_plan, record_answer
from ru_ya.synthesize.conclude import conclude

TTL = timedelta(hours=24)
MAX_ROUNDS = 2


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass
class SessionRecord:
    id: UUID
    language: str
    expires_at: datetime
    state: SessionState = SessionState.CREATED
    questionnaire: Questionnaire | None = None
    parse: DreamParse | None = None
    matches: list[Match] = field(default_factory=list)
    plan: QuestionPlan = field(default_factory=QuestionPlan)
    judged: bool = True
    notices: tuple[str, ...] = ()
    round: int = 0
    pending: list[FollowUpQuestion] = field(default_factory=list)
    conclusion: ConclusionPayload | None = None
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


class InMemorySessionStore:
    """Holds sessions until they are discarded or expire. Nothing is written to disk."""

    def __init__(self, ttl: timedelta = TTL, clock: Callable[[], datetime] = _now) -> None:
        self._sessions: dict[UUID, SessionRecord] = {}
        self._ttl = ttl
        self._clock = clock
        self._lock = threading.Lock()

    def create(self, body: SessionCreate) -> SessionRecord:
        self.purge_expired()
        record = SessionRecord(id=uuid4(), language=body.language, expires_at=self._clock() + self._ttl)
        with self._lock:
            self._sessions[record.id] = record
        return record

    def get(self, session_id: UUID) -> SessionRecord | None:
        self.purge_expired()
        return self._sessions.get(session_id)

    def delete(self, session_id: UUID) -> bool:
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def purge_expired(self) -> int:
        now = self._clock()
        with self._lock:
            dead = [k for k, r in self._sessions.items() if r.expires_at <= now]
            for k in dead:
                del self._sessions[k]
        return len(dead)


class SessionOrchestrator:
    def __init__(
        self,
        rules: RuleStore,
        client: LLMClient | None = None,
        store: InMemorySessionStore | None = None,
    ) -> None:
        self.rules = rules
        self.client = client
        self.store = store or InMemorySessionStore()

    def create_session(self, body: SessionCreate) -> SessionSnapshot:
        return self._snapshot(self.store.create(body))

    def save_questionnaire(self, session_id: UUID, questionnaire: Questionnaire) -> SessionSnapshot:
        record = self._require(session_id)
        with record.lock:
            if record.state not in (SessionState.CREATED, SessionState.QUESTIONNAIRE_COMPLETE):
                raise ValueError("The dream has already been submitted")
            record.questionnaire = questionnaire
            record.state = SessionState.QUESTIONNAIRE_COMPLETE
            return self._snapshot(record)

    def submit_dream(self, session_id: UUID, body: DreamSubmit) -> SessionSnapshot:
        record = self._require(session_id)
        with record.lock:
            if record.state != SessionState.QUESTIONNAIRE_COMPLETE:
                raise ValueError(
                    "Complete the questionnaire before submitting a dream"
                    if record.state == SessionState.CREATED
                    else "The dream has already been submitted"
                )
            parse = parse_dream(
                body.narrative, questionnaire=record.questionnaire, store=self.rules, client=self.client
            )
            guard = evaluate(parse)
            if guard.refuse:
                record.state = SessionState.REFUSED
                record.conclusion = ConclusionPayload(refused=True, message=guard.message)
                return self._snapshot(record)
            record.parse, record.notices = parse, guard.notices
            self._match(record)
            record.plan = build_plan(record.matches, parse, self.client)
            self._ask_or_finish(record)
            return self._snapshot(record)

    def answer_follow_ups(self, session_id: UUID, body: FollowUpAnswers) -> SessionSnapshot:
        record = self._require(session_id)
        with record.lock:
            if record.state != SessionState.AWAITING_FOLLOWUPS or record.parse is None:
                raise ValueError("Session is not awaiting follow-ups")
            free_text = False
            for question in record.pending:
                value = (body.answers.get(question.slot) or "").strip()[:500]
                probe = record.plan.find(question.slot)
                if not value or probe is None:
                    continue
                if not apply_answer(probe, value, record.matches, record.parse):
                    record_answer(record.parse, question.prompt_en, value)
                    free_text = True
            if free_text:  # only the user's own wording needs judging again
                undecided = [m for m in record.matches if m.verdict == "open"]
                record.judged &= judge(undecided, record.parse, self.client)
            record.round += 1
            self._ask_or_finish(record)
            return self._snapshot(record)

    def conclude(self, session_id: UUID) -> Iterator[dict]:
        record = self._require(session_id)
        with record.lock:
            if record.conclusion is not None:
                event = "refused" if record.conclusion.refused else "done"
                yield {"event": event, "data": record.conclusion.model_dump()}
                return
            if record.parse is None:
                raise ValueError("Submit a dream first")
            yield {"event": "drafting", "data": {"rules_compared": len(record.matches)}}
            record.conclusion = conclude(
                parse=record.parse, matches=record.matches, store=self.rules,
                questionnaire=record.questionnaire, client=self.client,
                notices=record.notices, judged=record.judged,
            )
            record.pending = []
            record.state = SessionState.CONCLUDED
        yield {"event": "done", "data": record.conclusion.model_dump()}

    def get(self, session_id: UUID) -> SessionSnapshot:
        return self._snapshot(self._require(session_id))

    def get_conclusion(self, session_id: UUID) -> ConclusionPayload:
        record = self._require(session_id)
        if record.conclusion is None:
            raise ValueError("No conclusion yet")
        return record.conclusion

    def delete(self, session_id: UUID) -> None:
        if not self.store.delete(session_id):
            raise KeyError("Session not found")

    def _match(self, record: SessionRecord) -> None:
        assert record.parse is not None
        record.matches = find_candidates(record.parse, self.rules)
        record.judged = judge(record.matches, record.parse, self.client)

    def _ask_or_finish(self, record: SessionRecord) -> None:
        record.pending = record.plan.next_round(record.matches) if record.round < MAX_ROUNDS else []
        record.state = (
            SessionState.AWAITING_FOLLOWUPS if record.pending else SessionState.READY_TO_CONCLUDE
        )

    def _require(self, session_id: UUID) -> SessionRecord:
        record = self.store.get(session_id)
        if record is None:
            raise KeyError("Session not found")
        return record

    @staticmethod
    def _snapshot(record: SessionRecord) -> SessionSnapshot:
        return SessionSnapshot(
            id=record.id,
            state=record.state,
            language=record.language,
            understood=[f.text for f in record.parse.facts if f.origin != "answer"] if record.parse else [],
            follow_up_round=record.round,
            pending_follow_ups=record.pending,
            expires_at=record.expires_at,
        )
