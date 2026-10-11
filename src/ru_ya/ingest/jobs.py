"""In-memory ingest job queue for the admin portal."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from ru_ya.config import get_settings
from ru_ya.ingest.corpus_catalog import CatalogBook, resolve_book
from ru_ya.ingest.pdf_extract import OcrCancelled
from ru_ya.ingest.pipeline import IngestSpec, ingest_pdf


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class IngestJob:
    id: str
    book_id: str
    title: str
    path: str
    status: JobStatus = JobStatus.QUEUED
    tier: int = 2
    max_pages: int | None = None
    enable_ocr: bool = True
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    started_at: str | None = None
    finished_at: str | None = None
    result: dict[str, Any] = field(default_factory=dict)
    progress: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    cancel_requested: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "book_id": self.book_id,
            "title": self.title,
            "path": self.path,
            "status": self.status.value,
            "tier": self.tier,
            "max_pages": self.max_pages,
            "enable_ocr": self.enable_ocr,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "result": self.result,
            "progress": self.progress,
            "error": self.error,
        }


class IngestQueue:
    def __init__(self) -> None:
        self._jobs: dict[str, IngestJob] = {}
        self._order: list[str] = []
        self._lock = threading.Lock()
        self._worker: threading.Thread | None = None
        self._stop = threading.Event()

    def enqueue(
        self,
        books: list[CatalogBook],
        *,
        max_pages: int | None = None,
        enable_ocr: bool = True,
        sequential: bool = True,
    ) -> list[IngestJob]:
        created: list[IngestJob] = []
        with self._lock:
            for book in books:
                job = IngestJob(
                    id=str(uuid.uuid4()),
                    book_id=book.id,
                    title=book.title,
                    path=str(book.path),
                    tier=book.tier,
                    max_pages=max_pages,
                    enable_ocr=enable_ocr,
                )
                self._jobs[job.id] = job
                self._order.append(job.id)
                created.append(job)
            if sequential:
                self._ensure_worker()
            else:
                for job in created:
                    threading.Thread(
                        target=self._run_one, args=(job.id,), daemon=True
                    ).start()
        return created

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            return [self._jobs[i].to_dict() for i in self._order]

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.to_dict() if job else None

    def cancel_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if job.status == JobStatus.QUEUED:
                job.status = JobStatus.CANCELLED
                job.finished_at = datetime.now(timezone.utc).isoformat()
                job.error = "cancelled"
            elif job.status == JobStatus.RUNNING:
                job.cancel_requested = True
                job.progress = {
                    **job.progress,
                    "message": "Cancel requested — stopping after current OCR page…",
                }
            return job.to_dict()

    def cancel_active(self) -> dict[str, Any]:
        """Cancel the running job (cooperative) and all queued jobs."""
        cancelled_ids: list[str] = []
        with self._lock:
            for job_id in self._order:
                job = self._jobs[job_id]
                if job.status == JobStatus.QUEUED:
                    job.status = JobStatus.CANCELLED
                    job.finished_at = datetime.now(timezone.utc).isoformat()
                    job.error = "cancelled"
                    cancelled_ids.append(job_id)
                elif job.status == JobStatus.RUNNING:
                    job.cancel_requested = True
                    job.progress = {
                        **job.progress,
                        "message": "Cancel requested — stopping after current OCR page…",
                    }
                    cancelled_ids.append(job_id)
        return {"cancelled": len(cancelled_ids), "job_ids": cancelled_ids}

    def _ensure_worker(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        self._stop.clear()
        self._worker = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker.start()

    def _next_queued(self) -> str | None:
        with self._lock:
            for job_id in self._order:
                if self._jobs[job_id].status == JobStatus.QUEUED:
                    return job_id
        return None

    def _worker_loop(self) -> None:
        while not self._stop.is_set():
            job_id = self._next_queued()
            if not job_id:
                return
            self._run_one(job_id)

    def _set_progress(self, job_id: str, progress: dict[str, Any]) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job and job.status == JobStatus.RUNNING:
                job.progress = progress

    def _is_cancel_requested(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            return bool(job and job.cancel_requested)

    def _run_one(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job.status != JobStatus.QUEUED:
                return
            job.status = JobStatus.RUNNING
            job.started_at = datetime.now(timezone.utc).isoformat()
            job.progress = {"stage": "start", "message": "Starting ingest…"}

        settings = get_settings()
        try:
            book = resolve_book(job.book_id)
            if book is None:
                raise FileNotFoundError(f"Unknown book_id: {job.book_id}")
            if not settings.database_url:
                raise RuntimeError("DATABASE_URL is not configured")
            if self._is_cancel_requested(job_id):
                raise OcrCancelled("ingest cancelled before start")

            spec = IngestSpec(
                path=Path(job.path),
                title=book.title,
                author=book.author,
                reliability_tier=job.tier or book.tier,
                collection=book.collection,
                lang=book.lang,
                topic_tags=book.topic_tags,
                max_pages=job.max_pages,
                enable_ocr=job.enable_ocr and settings.ruya_ocr_enabled,
            )
            result = ingest_pdf(
                spec,
                database_url=settings.database_url,
                on_progress=lambda p: self._set_progress(job_id, p),
                should_cancel=lambda: self._is_cancel_requested(job_id),
            )
            with self._lock:
                job = self._jobs[job_id]
                job.finished_at = datetime.now(timezone.utc).isoformat()
                if job.cancel_requested:
                    job.status = JobStatus.CANCELLED
                    job.error = "cancelled"
                    job.progress = {"stage": "cancelled", "message": "Cancelled"}
                elif result.document_id:
                    job.status = JobStatus.COMPLETED
                    job.progress = {
                        "stage": "done",
                        "message": "Completed",
                        "pages_done": result.pages_extracted,
                        "pages_total": result.pages_extracted,
                    }
                    job.result = {
                        "document_id": result.document_id,
                        "chunks": result.chunks,
                        "pages_extracted": result.pages_extracted,
                        "used_ocr": result.used_ocr,
                        "pageindex": result.pageindex,
                        "embedding_backend": result.embedding_backend,
                        "warnings": result.warnings,
                    }
                else:
                    job.status = JobStatus.FAILED
                    job.error = "; ".join(result.warnings) or "ingest failed"
                    job.result = {"warnings": result.warnings}
        except OcrCancelled:
            with self._lock:
                job = self._jobs[job_id]
                job.status = JobStatus.CANCELLED
                job.error = "cancelled"
                job.finished_at = datetime.now(timezone.utc).isoformat()
                job.progress = {"stage": "cancelled", "message": "Cancelled"}
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                job = self._jobs[job_id]
                job.status = JobStatus.FAILED
                job.error = str(exc)
                job.finished_at = datetime.now(timezone.utc).isoformat()


_QUEUE: IngestQueue | None = None


def get_ingest_queue() -> IngestQueue:
    global _QUEUE
    if _QUEUE is None:
        _QUEUE = IngestQueue()
    return _QUEUE
