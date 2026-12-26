"""Download the source books and extract their rules.

    python scripts/build_rules.py --dry-run               count passages, spend nothing
    python scripts/build_rules.py --book nabulsi --only حية نار   some entries
    python scripts/build_rules.py --max-cost 5            all books, stop at $5

Finished passages are cached, so an interrupted run resumes without paying twice.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")

from ru_ya.config import get_settings
from ru_ya.ingest.pipeline import save_book
from ru_ya.knowledge.books import BOOKS
from ru_ya.knowledge.extract import audit, clause_index, extract_book, windows
from ru_ya.knowledge.rules import Rule, read_rules
from ru_ya.knowledge.segment import split_clauses
from ru_ya.knowledge.source_text import read_openiti
from ru_ya.knowledge.speech import separate
from ru_ya.knowledge.tidy import tidy
from ru_ya.llm.client import LLMError, get_llm_client

MANUALS = ["shihab", "ghannam", "fath", "shahin", "nabulsi", "sirin"]  # the rest is built by build_authentic.py


def fetch(book_id: str) -> str:
    path = ROOT / "data" / "books" / f"{book_id}.txt"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        resp = httpx.get(BOOKS[book_id].source_url, timeout=120, follow_redirects=True)
        resp.raise_for_status()
        path.write_bytes(resp.content)
    text = path.read_text(encoding="utf-8")
    if span := BOOKS[book_id].span:
        start = text.index(span[0])
        text = text[text.rindex("\n", 0, start) : text.index(span[1], start)]
    return text


def merge(book_id: str, fresh: list[Rule], covered: set[int]) -> list[Rule]:
    """A partial build replaces only the clauses it re-read; everything else is kept."""
    path = Path(get_settings().ruya_rules_dir) / f"{book_id}.jsonl"
    kept = read_rules(path) if path.exists() else []
    return [r for r in kept if clause_index(r) not in covered] + fresh


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--book", choices=MANUALS, action="append")
    ap.add_argument("--only", nargs="+", help="exact entry heading to include (repeatable)")
    ap.add_argument("--model")
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--max-cost", type=float, default=5.0, help="stop once this many dollars are spent")
    ap.add_argument("--free", action="store_true", help="the model is a free one (reasoning is switched off)")
    ap.add_argument("--fallback", action="store_true", help="use the RUYA_FALLBACK_* model (Gemini's free tier)")
    ap.add_argument("--audit-model", help="another model for the second reading; two models rarely err alike")
    ap.add_argument("--no-audit", action="store_true", help="skip the second reading of every rule")
    ap.add_argument("--to-db", action="store_true", help="also write to DATABASE_URL (run migrate_db.py first)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    settings = get_settings()
    if args.to_db and not settings.database_url:
        ap.error("--to-db needs DATABASE_URL")
    client = get_llm_client()
    if args.free:
        client.allow_free_models()
    model = args.model or settings.ruya_llm_extract_model or settings.ruya_llm_model
    if args.fallback:
        client = client.fallback or ap.error("RUYA_FALLBACK_API_KEY is not set")
        model = args.model or client.model
    failed = False
    for book_id in args.book or MANUALS:
        clauses = split_clauses(read_openiti(fetch(book_id), paragraphs=BOOKS[book_id].paragraphs))
        if args.only:
            clauses = [c for c in clauses if c.heading in args.only]
        total = sum(1 for _ in windows(clauses))
        print(f"{book_id}: {len(clauses)} clauses, {total} passages, model {model}", flush=True)
        if args.dry_run or not clauses:
            continue

        def progress(done: int, count: int) -> None:
            if done % 20 == 0 or done == count:
                print(f"  {done}/{count}  ${client.usage.cost:.2f}", flush=True)

        rules, report = extract_book(
            client, clauses, book_id=book_id, title=BOOKS[book_id].title, model=model,
            cache_dir=Path(settings.ruya_rules_dir) / "cache", workers=args.workers,
            on_progress=progress, should_cancel=lambda: client.usage.cost >= args.max_cost,
        )
        print(f"  {len(rules)} rules, {len(report.failed_windows)} failed passages, rejected {report.rejected}")
        if client.usage.cost >= args.max_cost:
            print(f"  stopped at the ${args.max_cost} limit, nothing saved; rerun to continue from the cache")
            failed = True
            break
        if not rules or len(report.failed_windows) > report.windows * 0.02:
            print(f"  too many failures, nothing saved; rerun to retry them. Last error: {report.last_error[:300]}")
            failed = True
            continue
        if not args.no_audit:
            total_rules = len(rules)
            try:
                rules, dropped = audit(
                    client, rules, clauses, model=args.audit_model or model, workers=args.workers,
                    cache_dir=Path(settings.ruya_rules_dir) / "cache",
                )
            except LLMError as exc:
                print(f"  nothing saved: {exc}; rerun to continue")
                failed = True
                continue
            reasons = dict(Counter(reason for _, reason in dropped))
            print(f"  audit: {len(dropped)} of {total_rules} rules dropped {reasons}")
        try:
            rules = separate(rules, clauses, client, model=args.audit_model or model,
                             cache_dir=Path(settings.ruya_rules_dir) / "cache")
        except LLMError as exc:
            print(f"  nothing saved: {exc}; rerun to continue")
            failed = True
            continue
        audited, rules = len(rules), tidy(rules, clauses)
        print(f"  tidy: {audited - len(rules)} rules dropped that do not stand on their own")
        if args.only:
            rules = merge(book_id, rules, {c.index for c in clauses})
        save_book(BOOKS[book_id], rules, to_db=args.to_db)
        print(f"  {len(rules)} rules saved")
    print(f"spent ${client.usage.cost:.2f}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
