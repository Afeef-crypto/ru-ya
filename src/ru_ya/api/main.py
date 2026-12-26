from __future__ import annotations

import asyncio
import contextlib
from collections import Counter

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ru_ya import __version__
from ru_ya.api.deps import get_orchestrator
from ru_ya.api.routes_ingest import router as ingest_router
from ru_ya.api.routes_sessions import router as sessions_router
from ru_ya.api.routes_sources import router as sources_router
from ru_ya.api.routes_stt import router as stt_router
from ru_ya.orchestrator.session import SessionOrchestrator

PURGE_EVERY_SECONDS = 300


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    """Delete expired sessions on a timer, so the 24h promise holds even with no traffic."""

    async def purge() -> None:
        while True:
            await asyncio.sleep(PURGE_EVERY_SECONDS)
            get_orchestrator().store.purge_expired()

    task = asyncio.create_task(purge())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(
    title="Ru-ya API",
    version=__version__,
    description="Cite-or-abstain Islamic dream interpretation assistant",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"
app.include_router(sessions_router, prefix=API_PREFIX)
app.include_router(sources_router, prefix=API_PREFIX)
app.include_router(ingest_router, prefix=API_PREFIX)
app.include_router(stt_router, prefix=API_PREFIX)


@app.get("/health")
def health(orch: SessionOrchestrator = Depends(get_orchestrator)):
    """`ready` is false when readings would be empty or keyword-only, so problems are visible."""
    rules = orch.rules
    llm = bool(orch.client and orch.client.enabled)
    return {
        "status": "ok",
        "version": __version__,
        "ready": bool(rules.rules) and llm,
        "llm_configured": llm,
        "rules": {"origin": rules.origin, "total": len(rules.rules), **Counter(r.book_id for r in rules.rules)},
    }
