from __future__ import annotations

from functools import lru_cache

from ru_ya.orchestrator.session import SessionOrchestrator
from ru_ya.retrieve.hybrid import HybridRetriever


@lru_cache
def get_orchestrator() -> SessionOrchestrator:
    # Prefer live Postgres/pgvector search; do not silently fall back to seed fixtures
    # when DATABASE_URL is configured (that produced generic "hardcoded" readings).
    retriever = HybridRetriever(prefer_pg=True)
    return SessionOrchestrator(retriever=retriever)
