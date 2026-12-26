#!/usr/bin/env python
"""Translate the Arabic quotations of the scholars and dream books into English. Resumable.

    python scripts/translate.py              the main model
    python scripts/translate.py --fallback   the RUYA_FALLBACK_* model
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ru_ya.config import get_settings
from ru_ya.knowledge import translate as tr
from ru_ya.knowledge.rules import read_rules, write_rules
from ru_ya.llm.client import get_llm_client


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fallback", action="store_true")
    ap.add_argument("--model")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--book", action="append", help="only this book (repeatable)")
    args = ap.parse_args()
    s, client = get_settings(), get_llm_client()
    if args.fallback:
        client = client.fallback or ap.error("RUYA_FALLBACK_API_KEY is not set")
    missing = 0
    for folder in (Path(s.ruya_authentic_dir), Path(s.ruya_rules_dir)):
        for path in sorted(folder.glob("*.jsonl")):
            if args.book and path.stem not in args.book:
                continue
            rules = read_rules(path)
            left = tr.translate(client, rules, folder / "translations.json", model=args.model or client.model, workers=args.workers)
            rules = tr.attach(rules, tr.load(folder / "translations.json"))
            if folder == Path(s.ruya_authentic_dir):  # these ship with the code; the others are joined on loading
                write_rules(path, rules)
            print(f"{path.stem}: {sum(r.quote_en is not None for r in rules)} of {len(rules)} in English", flush=True)
            missing += left
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
