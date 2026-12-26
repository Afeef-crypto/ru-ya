from __future__ import annotations

from functools import lru_cache

from ru_ya.knowledge.store import load_store
from ru_ya.llm.client import get_llm_client
from ru_ya.orchestrator.session import SessionOrchestrator


@lru_cache
def get_orchestrator() -> SessionOrchestrator:
    return SessionOrchestrator(rules=load_store(), client=get_llm_client())
