"""Ingest one curated PDF into Supabase (extract/OCR → PageIndex → embed → DB)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ru_ya.config import get_settings  # noqa: E402
from ru_ya.ingest.pipeline import IngestSpec, ingest_pdf  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, help="Path to PDF")
    parser.add_argument("--title", type=str, default=None)
    parser.add_argument("--author", type=str, default=None)
    parser.add_argument("--tier", type=int, default=2, choices=[1, 2, 3])
    parser.add_argument("--collection", type=str, default="curated-pdf")
    parser.add_argument("--lang", type=str, default="ar")
    parser.add_argument("--tags", type=str, default="ta'bir", help="Comma-separated topic tags")
    parser.add_argument("--max-pages", type=int, default=None)
    parser.add_argument("--no-ocr", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Extract/chunk only; no DB write")
    args = parser.parse_args()

    pdf = args.pdf
    if not pdf.exists():
        print(json.dumps({"STATUS": "missing_file", "path": str(pdf)}))
        return 2

    settings = get_settings()
    spec = IngestSpec(
        path=pdf,
        title=args.title or pdf.stem,
        author=args.author,
        reliability_tier=args.tier,
        collection=args.collection,
        lang=args.lang,
        topic_tags=[t.strip() for t in args.tags.split(",") if t.strip()],
        max_pages=args.max_pages,
        enable_ocr=not args.no_ocr and settings.ruya_ocr_enabled,
    )

    if args.dry_run:
        from ru_ya.ingest.pipeline import prepare_chunks_from_pdf

        chunks, tree, warnings, used_ocr = prepare_chunks_from_pdf(spec)
        payload = {
            "STATUS": "dry_run",
            "title": spec.title,
            "chunks": len(chunks),
            "pages": len({c.metadata.get("page") for c in chunks}),
            "pageindex": tree is not None,
            "used_ocr": used_ocr,
            "warnings": warnings,
            "sample": (chunks[0].text_original[:240] if chunks else ""),
        }
        sys.stdout.buffer.write(
            (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        )
        return 0 if chunks else 1

    if not settings.database_url:
        print(json.dumps({"STATUS": "missing_database_url"}))
        return 2

    result = ingest_pdf(spec, database_url=settings.database_url)
    print(
        json.dumps(
            {
                "STATUS": "ok" if result.document_id else "fail",
                "document_id": result.document_id,
                "title": result.title,
                "pages_extracted": result.pages_extracted,
                "chunks": result.chunks,
                "used_ocr": result.used_ocr,
                "pageindex": result.pageindex,
                "embedding_backend": result.embedding_backend,
                "warnings": result.warnings,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if result.document_id else 1


if __name__ == "__main__":
    raise SystemExit(main())
