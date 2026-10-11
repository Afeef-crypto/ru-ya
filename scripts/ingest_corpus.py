"""Batch-ingest PDFs under Dream-Interpretation-Books-PDFs with provisional tiers."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ru_ya.config import get_settings  # noqa: E402
from ru_ya.ingest.pipeline import IngestSpec, ingest_pdf  # noqa: E402

DEFAULT_ROOT = ROOT / "Dream-Interpretation-Books-PDFs" / "Dream-Interpretation-Books-PDFs"

# Provisional tiers — pending scholar review (do not treat as certified).
FOLDER_DEFAULTS = {
    "1 - Hadith Dream Chapters": {"tier": 1, "tags": ["taxonomy", "ta'bir", "hadith"]},
    "2 - Commentaries and Classical Imams": {"tier": 1, "tags": ["commentary", "ta'bir"]},
    "3 - Classical Tabir Books": {"tier": 2, "tags": ["symbol", "ta'bir", "dictionary"]},
    "4 - Modern Salafi and Sunni Books": {"tier": 2, "tags": ["fatwa", "ta'bir", "adab"]},
}


def infer_meta(pdf: Path) -> dict:
    parent = pdf.parent.name
    defaults = FOLDER_DEFAULTS.get(parent, {"tier": 3, "tags": ["ta'bir"]})
    tier = defaults["tier"]
    tags = list(defaults["tags"])
    name = pdf.stem.lower()
    if "ibn sirin" in name or "tafaul" in name or "mujam tafsir" in name:
        tier = 3
        tags = ["symbol", "dictionary", "disputed_attribution"]
    author = None
    if "dinawari" in name:
        author = "al-Dinawari"
    elif "nabulsi" in name:
        author = "al-Nabulsi"
    elif "bukhari" in name:
        author = "al-Bukhari"
    elif "muslim" in name:
        author = "Muslim"
    elif "ibn hajar" in name or "fath" in name:
        author = "Ibn Hajar"
    elif "ibn al-qayyim" in name or "al-ruh" in name:
        author = "Ibn al-Qayyim"
    return {"tier": tier, "tags": tags, "author": author, "collection": parent}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--max-pages", type=int, default=None, help="Cap pages per book (smoke)")
    parser.add_argument("--limit", type=int, default=None, help="Max PDFs to process")
    parser.add_argument("--no-ocr", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--glob", type=str, default="**/*.pdf")
    args = parser.parse_args()

    settings = get_settings()
    pdfs = sorted(args.root.glob(args.glob))
    if args.limit:
        pdfs = pdfs[: args.limit]

    results = []
    for pdf in pdfs:
        meta = infer_meta(pdf)
        spec = IngestSpec(
            path=pdf,
            title=pdf.stem,
            author=meta["author"],
            reliability_tier=meta["tier"],
            collection=meta["collection"],
            topic_tags=meta["tags"],
            max_pages=args.max_pages,
            enable_ocr=not args.no_ocr and settings.ruya_ocr_enabled,
        )
        print(f"INGEST {pdf.name} tier={meta['tier']}", flush=True)
        if args.dry_run:
            from ru_ya.ingest.pipeline import prepare_chunks_from_pdf

            chunks, tree, warnings, used_ocr = prepare_chunks_from_pdf(spec)
            results.append(
                {
                    "file": pdf.name,
                    "chunks": len(chunks),
                    "pageindex": tree is not None,
                    "used_ocr": used_ocr,
                    "warnings": warnings[:3],
                }
            )
            continue
        if not settings.database_url:
            print("STATUS=missing_database_url")
            return 2
        result = ingest_pdf(spec, database_url=settings.database_url)
        results.append(
            {
                "file": pdf.name,
                "document_id": result.document_id,
                "chunks": result.chunks,
                "used_ocr": result.used_ocr,
                "pageindex": result.pageindex,
                "backend": result.embedding_backend,
                "warnings": result.warnings[:3],
            }
        )

    print(json.dumps({"STATUS": "ok", "count": len(results), "results": results}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
