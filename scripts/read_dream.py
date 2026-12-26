#!/usr/bin/env python
"""Read one dream from the command line, showing every rule considered and why.

    python scripts/read_dream.py "I killed a black snake in my bedroom"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")

from ru_ya.guardrails.policy import evaluate
from ru_ya.knowledge.store import load_store
from ru_ya.llm.client import get_llm_client
from ru_ya.parser.dream_parser import parse_dream
from ru_ya.reason.match import find_candidates, judge
from ru_ya.reason.questions import build_plan
from ru_ya.synthesize.conclude import conclude


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dream")
    ap.add_argument("--all", action="store_true", help="also list excluded and open rules")
    args = ap.parse_args()

    store, client = load_store(), get_llm_client()
    parse = parse_dream(args.dream, questionnaire=None, store=store, client=client)
    print("UNDERSTOOD" + ("  (keywords only: the model was unavailable)" if parse.degraded else ""))
    print("  symbols:", ", ".join(s.symbol for s in parse.symbols) or "-")
    for f in parse.facts:
        print(f"  {f.fact_id} {f.text}")
    decision = evaluate(parse)
    if decision.refuse:
        print("\nREFUSED:", decision.message)
        return 0

    matches = find_candidates(parse, store)
    judged = judge(matches, parse, client)
    for verdict in ("applies", "general", *(("open", "excluded") if args.all else ())):
        for m in (m for m in matches if m.verdict == verdict):
            conds = "; ".join(f"{c.text} [{s}]" for c, s in zip(m.rule.conditions, m.statuses, strict=True))
            print(f"\n{verdict.upper()}  {m.rule.symbol}: {m.rule.meaning}\n  if {conds or '(no condition)'}")
            print(f"  {m.rule.quote}  [{m.rule.rule_id}, {m.rule.page}]")

    print("\nWOULD ASK")
    for q in build_plan(matches, parse, client).next_round(matches):
        print(f"  {q.prompt_en}  ({' / '.join(o.label_en for o in q.options)})")

    out = conclude(parse=parse, matches=matches, store=store, questionnaire=None, client=client, judged=judged)
    print("\nREADING")
    print("\n".join(f"  {s.text}  {s.rule_ids}" for s in out.overview) or f"  {out.message}")
    print(f"  {out.strength}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
