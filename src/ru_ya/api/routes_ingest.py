from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ru_ya.config import get_settings
from ru_ya.ingest.corpus_catalog import list_catalog_books, resolve_book
from ru_ya.ingest.jobs import get_ingest_queue
from ru_ya.ingest.pdf_extract import extract_pdf


def local_only(request: Request) -> None:
    """Ingest spends LLM credit and exposes file paths, so it is reachable from this machine only."""
    host = request.client.host if request.client else ""
    if host not in {"127.0.0.1", "::1", "testclient"}:
        raise HTTPException(status_code=403, detail="Ingest is available on the local machine only")


router = APIRouter(prefix="/ingest", tags=["ingest"], dependencies=[Depends(local_only)])


class IngestEnqueueRequest(BaseModel):
    book_ids: list[str] = Field(min_length=1)
    max_pages: int | None = Field(default=None, ge=1)
    enable_ocr: bool = True
    mode: Literal["sequential", "parallel"] = "sequential"


@router.get("/books")
def list_books():
    books = list_catalog_books()
    by_collection: dict[str, list] = {}
    for book in books:
        by_collection.setdefault(book.collection, []).append(book.to_dict())
    return {
        "count": len(books),
        "corpus_root": str(get_settings().ruya_corpus_root or ""),
        "collections": by_collection,
        "books": [b.to_dict() for b in books],
    }


@router.get("/books/{book_id}/preview")
def preview_book(book_id: str, max_pages: int = 2, enable_ocr: bool = True):
    book = resolve_book(book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")
    extracted = extract_pdf(
        book.path,
        max_pages=max_pages,
        enable_ocr=enable_ocr and get_settings().ruya_ocr_enabled,
    )
    sample = extracted.full_text[:500]
    return {
        "book": book.to_dict(),
        "pages": extracted.page_count,
        "used_ocr": extracted.used_ocr,
        "arabic_ratio": extracted.arabic_ratio,
        "warnings": extracted.warnings,
        "sample": sample,
    }


@router.post("/jobs")
def enqueue_jobs(body: IngestEnqueueRequest):
    books = []
    missing = []
    for book_id in body.book_ids:
        book = resolve_book(book_id)
        if book is None:
            missing.append(book_id)
        else:
            books.append(book)
    if missing:
        raise HTTPException(status_code=404, detail={"missing": missing})
    if not get_settings().ruya_llm_api_key:
        raise HTTPException(status_code=400, detail="RUYA_LLM_API_KEY is not configured")

    queue = get_ingest_queue()
    jobs = queue.enqueue(
        books,
        max_pages=body.max_pages,
        enable_ocr=body.enable_ocr,
        sequential=body.mode == "sequential",
    )
    return {"queued": len(jobs), "jobs": [j.to_dict() for j in jobs]}


@router.get("/jobs")
def list_jobs():
    return {"jobs": get_ingest_queue().list_jobs()}


@router.post("/jobs/cancel-active")
def cancel_active_jobs():
    """Cancel running job (cooperative) and all queued jobs."""
    return get_ingest_queue().cancel_active()


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    job = get_ingest_queue().cancel_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    job = get_ingest_queue().get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job
