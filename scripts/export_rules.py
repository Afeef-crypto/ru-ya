#!/usr/bin/env python
"""Write every interpretation, classified by school and scholar, to one table for research.

    python scripts/export_rules.py                      data/rules/classified.csv
    python scripts/export_rules.py --symbol fire        only one symbol, printed
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")

from ru_ya.config import get_settings
from ru_ya.knowledge.books import SCHOOLS
from ru_ya.knowledge.store import load_store

COLUMNS = ["school", "rank", "scholar", "reporting_from", "one_dreamer", "symbol", "conditions", "unless", "meaning",
           "polarity", "arabic", "english", "machine_translated", "book", "page", "evidence", "rule_id"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbol")
    ap.add_argument("--out", type=Path, default=Path(get_settings().ruya_rules_dir) / "classified.csv")
    args = ap.parse_args()
    store = load_store(database=False)
    order = list(SCHOOLS)
    rows = []
    for r in store.lookup([args.symbol]) if args.symbol else store.rules:
        book, source = store.book(r.book_id), store.source(r)
        rows.append(dict(zip(COLUMNS, (
            SCHOOLS[source.school], source.tier, book.author_en, source.reported_from or "",
            "yes" if source.one_dreamer else "", r.symbol, "; ".join(c.text for c in r.conditions),
            "; ".join(c.text for c in r.unless), r.meaning, r.polarity, r.quote, r.quote_en or "",
            "yes" if r.machine_translated else "", book.title_en, r.page or "", r.evidence or "", r.rule_id,
        ), strict=True)))
    rows.sort(key=lambda x: (next(i for i, s in enumerate(order) if SCHOOLS[s] == x["school"]), x["rank"],
                             x["scholar"], x["one_dreamer"], x["symbol"]))
    if args.symbol:
        for x in rows:
            print(f"[{x['school']} · {x['scholar']}{' · from ' + x['reporting_from'] if x['reporting_from'] else ''}] "
                  f"{x['conditions'] or '(general)'}{' UNLESS ' + x['unless'] if x['unless'] else ''} -> {x['meaning']} ({x['book']} {x['page']})")
        return 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8-sig", newline="") as fh:  # the BOM makes Excel read the Arabic
        writer = csv.DictWriter(fh, COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} interpretations written to {args.out}")
    for (school, scholar), n in Counter((x["school"], x["scholar"]) for x in rows).items():
        print(f"  {school:28} {scholar:32} {n}")
    print(f"  without English: {sum(not x['english'] for x in rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
