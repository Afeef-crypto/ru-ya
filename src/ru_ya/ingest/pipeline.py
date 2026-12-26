"""Curated PDF -> page text -> clauses -> checked rules."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ru_ya.config import get_settings
from ru_ya.ingest.pdf_extract import OcrCancelled, extract_pdf
from ru_ya.knowledge.extract import audit, extract_book
from ru_ya.knowledge.rules import Rule, write_rules
from ru_ya.knowledge.segment import split_clauses
from ru_ya.knowledge.source_text import BookMeta, read_pages
from ru_ya.knowledge.store import save_to_db
from ru_ya.llm.client import get_llm_client

Progress = Callable[[dict], None]


@dataclass
class IngestSpec:
    book_id: str
    path: Path
    title: str
    author: str | None = None
    reliability_tier: int = 6
    max_pages: int | None = None
    enable_ocr: bool = True


@dataclass
class IngestResult:
    title: str
    pages_extracted: int = 0
    rules: int = 0
    failed_passages: int = 0
    used_ocr: bool = False
    warnings: list[str] = field(default_factory=list)


def ingest_pdf(
    spec: IngestSpec,
    *,
    on_progress: Progress | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> IngestResult:
    notify = on_progress or (lambda _: None)
    settings = get_settings()
    extracted = extract_pdf(
        spec.path, max_pages=spec.max_pages, enable_ocr=spec.enable_ocr,
        ocr_lang=settings.ruya_ocr_lang, on_progress=on_progress, should_cancel=should_cancel,
    )
    result = IngestResult(spec.title, used_ocr=extracted.used_ocr, warnings=list(extracted.warnings))
    pages = [(p.page_number, p.text) for p in extracted.pages if p.text.strip()]
    result.pages_extracted = len(pages)
    clauses = split_clauses(read_pages(pages))
    if not clauses:
        return result

    notify({"stage": "rules", "message": f"Extracting rules from {len(clauses)} clauses…"})
    client, model = get_llm_client(), settings.ruya_llm_extract_model or settings.ruya_llm_model
    rules, report = extract_book(
        client, clauses, book_id=spec.book_id, title=spec.title, model=model,
        cache_dir=Path(settings.ruya_rules_dir) / "cache",
        on_progress=lambda done, total: notify(
            {"stage": "rules", "pages_done": done, "pages_total": total, "message": f"Passage {done}/{total}"}
        ),
        should_cancel=should_cancel,
    )
    if should_cancel and should_cancel():
        raise OcrCancelled("ingest cancelled during rule extraction")
    notify({"stage": "rules", "message": f"Checking {len(rules)} rules against the Arabic…"})
    rules, dropped = audit(client, rules, clauses, model=model)
    if dropped:
        result.warnings.append(f"{len(dropped)} rules failed the second reading and were left out")
    result.rules, result.failed_passages = len(rules), len(report.failed_windows)
    if not rules:
        result.warnings.append("No rules could be extracted from this book")
        return result
    meta = BookMeta(
        spec.book_id, spec.title, spec.title, spec.author or "", spec.author or "", None, spec.reliability_tier
    )
    save_book(meta, rules)
    if settings.database_url:
        try:
            save_to_db(settings.database_url, meta, rules)
        except Exception as exc:  # noqa: BLE001 - the local copy is safe; report the rest
            result.warnings.append(f"Saved locally, but not to Postgres: {type(exc).__name__}")
    return result


def save_book(meta: BookMeta, rules: list[Rule], *, to_db: bool = False) -> None:
    """Write the local rule file, and Postgres when asked to."""
    settings = get_settings()
    folder = Path(settings.ruya_rules_dir)
    name = re.sub(r"[^\w-]", "_", meta.book_id)
    write_rules(folder / f"{name}.jsonl", rules)
    (folder / f"{name}.book.json").write_text(
        json.dumps(asdict(meta), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if to_db:
        save_to_db(settings.database_url, meta, rules)
