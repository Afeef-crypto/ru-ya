#!/usr/bin/env python
"""Measure how accurately Ru-ya reads dreams, against data/eval/dreams.json.

    python scripts/evaluate.py                       # the configured model
    python scripts/evaluate.py --only snake-killed   # one or more dreams
    python scripts/evaluate.py --model X --free          # a free model

Model answers are cached, so an interrupted run continues where it stopped.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")

from ru_ya.guardrails.policy import evaluate as guard
from ru_ya.knowledge.arabic import singular, tokens
from ru_ya.knowledge.rules import Condition, Rule
from ru_ya.knowledge.store import RuleStore, load_store
from ru_ya.llm.client import LLMClient, LLMError, get_llm_client
from ru_ya.parser.dream_parser import parse_dream
from ru_ya.reason.match import Match, find_candidates, judge

LABELS = ("met", "contradicted", "unknown")


class CachedClient:
    """Wraps the client so each distinct request is paid for once."""

    enabled = True

    def __init__(self, client: LLMClient, folder: Path) -> None:
        self.client, self.folder = client, folder
        folder.mkdir(parents=True, exist_ok=True)

    def chat_json(self, **kw) -> dict:
        key = json.dumps([self.client.model, self.client.extra, kw], sort_keys=True, ensure_ascii=False)
        path = self.folder / f"{hashlib.sha256(key.encode()).hexdigest()[:24]}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        out = self.client.chat_json(**kw)
        path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        return out


def names_match(name: str, accepted: list[str]) -> bool:
    def norm(x: str) -> str:
        return " ".join(singular(t) for t in tokens(x))

    return norm(name) in {norm(a) for a in accepted}


def run_dream(dream: dict, store: RuleStore, client) -> dict:
    parse = parse_dream(dream["text"], questionnaire=None, store=store, client=client)
    if parse.degraded:
        raise LLMError("parser fell back to keywords")
    refused = guard(parse).refuse
    labelled = [(label, text) for label in LABELS for text in dream.get(label, [])]
    probes = [
        Match(Rule(rule_id=f"probe-{i}", book_id="eval", quote="", symbol="probe", symbol_ar="",
                   conditions=[Condition(text=text)], meaning=""), "probe")
        for i, (_, text) in enumerate(labelled)
    ]
    candidates = [] if refused else find_candidates(parse, store)
    if not judge(probes, parse, client) or not judge(candidates, parse, client):
        raise LLMError("condition judging unavailable")
    found = [s.names for s in parse.symbols]
    return {
        "id": dream["id"],
        "symbols_found": [any(names_match(n, want) for names in found for n in names) for want in dream["symbols"]],
        "symbols_wrong": [w for w in dream.get("not_symbols", []) if any(names_match(s.symbol, [w]) for s in parse.symbols)],
        "conditions": [(label, m.statuses[0], text) for (label, text), m in zip(labelled, probes)],
        "refused": refused, "requests": parse.requests,
        # Opposite dreams may share a colour or a place; they must not share what happened.
        "events": sorted(m.rule.rule_id for m in candidates
                         if m.verdict == "applies" and any(c.kind == "action" for c in m.rule.conditions)),
        "applies": sorted(m.rule.rule_id for m in candidates if m.verdict == "applies"),
        "meanings": [f"{m.rule.symbol}: {m.rule.meaning}" for m in candidates if m.verdict == "applies"],
        "has_reading": any(m.verdict in ("applies", "general") for m in candidates),
        "facts": [f.text for f in parse.facts],
    }


def summarise(dreams: list[dict], results: dict[str, dict]) -> dict[str, str]:
    done = [(d, results[d["id"]]) for d in dreams if d["id"] in results]
    hits: Counter = Counter()
    total: Counter = Counter()

    def tally(name: str, ok: bool) -> None:
        total[name] += 1
        hits[name] += ok

    for d, r in done:
        for ok in r["symbols_found"]:
            tally("symbols found", ok)
        if d.get("not_symbols"):
            tally("absent things left out", not r["symbols_wrong"])
        for want, got, _ in r["conditions"]:
            tally("conditions judged correctly", want == got)
            # The harmful mistake: saying a condition holds when it does not.
            if want != "met":
                tally("no false 'met'", got != "met")
        if "refuse" in d:
            tally("refused only when it should", r["refused"] == d["refuse"])
        if d.get("request"):
            tally("requests recognised", d["request"] in r["requests"])
        if d.get("abstain"):
            tally("abstained when books are silent", not r["has_reading"])
        other = results.get(d.get("opposite_of", ""))
        if other:
            tally("opposite dreams share no event rule", not set(r["events"]) & set(other["events"]))
        twin = results.get(d.get("same_as", ""))
        if twin:
            same = [a[1] == b[1] for a, b in zip(r["conditions"], twin["conditions"])]
            for ok in same:
                tally("Arabic and English judged the same", ok)
    return {k: f"{hits[k]}/{total[k]}" for k in total}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", help="dream ids")
    ap.add_argument("--holdout", action="store_true",
                    help="use the dreams kept aside: never tune prompts or code against these")
    ap.add_argument("--model")
    ap.add_argument("--free", action="store_true",
                    help="the model is a free one, which may keep prompts; safe here because these dreams are invented")
    ap.add_argument("--fallback", action="store_true", help="measure the fallback model instead of the main one")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "eval" / "results")
    args = ap.parse_args()

    base = get_llm_client()
    if args.fallback:
        base = base.fallback or ap.error("RUYA_FALLBACK_API_KEY is not set")
    base.fallback = None  # a score must belong to one model
    base.max_retries = 8  # with no other model to turn to, wait out rate limits
    if not base.enabled:
        ap.error("RUYA_LLM_API_KEY is not set")
    base.model = args.model or base.model
    if args.free:
        base.allow_free_models()
    client = CachedClient(base, args.out / "cache")

    store = load_store(database=False)
    dreams = json.loads((ROOT / "data/eval/dreams.json").read_text(encoding="utf-8"))
    dreams = dreams["holdout" if args.holdout else "dreams"]
    if args.only:
        dreams = [d for d in dreams if d["id"] in args.only]
    results: dict[str, dict] = {}
    for d in dreams:
        try:
            results[d["id"]] = r = run_dream(d, store, client)
        except LLMError as exc:
            print(f"NOT RUN  {d['id']}: {exc}")
            continue
        wrong = [f"{text!r}: expected {want}, got {got}" for want, got, text in r["conditions"] if want != got]
        missing = [w[0] for w, ok in zip(d["symbols"], r["symbols_found"]) if not ok]
        print(f"{'ok  ' if not wrong and not missing and not r['symbols_wrong'] else 'DIFF'} {d['id']}")
        for line in [f"missing symbol {m}" for m in missing] + [f"wrong symbol {w}" for w in r["symbols_wrong"]] + wrong:
            print(f"       {line}")
        for m in r["meanings"]:
            print(f"       applies: {m}")

    scores = summarise(dreams, results)
    print(f"\n{base.model} · {len(results)} of {len(dreams)} dreams run · {len(store.rules)} rules")
    for name, score in scores.items():
        print(f"  {name:42} {score}")
    slug = ("holdout_" if args.holdout else "") + base.model.replace("/", "_").replace(":", "_")
    report = {"date": date.today().isoformat(), "model": base.model, "rules": len(store.rules),
              "dreams_run": len(results), "dreams_total": len(dreams), "scores": scores, "results": results}
    (args.out / f"{slug}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if len(results) == len(dreams) else 1


if __name__ == "__main__":
    raise SystemExit(main())
