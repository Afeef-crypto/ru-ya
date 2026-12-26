#!/usr/bin/env python
"""Check rules, language model and database. Read-only; never prints a key or a connection string."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ru_ya.config import get_settings
from ru_ya.knowledge.store import load_from_db, load_store
from ru_ya.llm.client import LLMError, get_llm_client

PING = {"type": "object", "additionalProperties": False, "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}


def main() -> int:
    s, ok = get_settings(), True

    counts = Counter(r.book_id for r in load_store(database=False).rules)
    ok &= bool(counts)
    print("rules     " + (", ".join(f"{b} {n}" for b, n in counts.items()) or "NONE: run scripts/build_authentic.py"))

    client = get_llm_client()
    fallback, client.fallback = client.fallback, None  # so that it cannot hide a failure of the main model
    for label, c in (("model", client), ("fallback", fallback)):
        if c is None:
            print(f"{label:9} not configured (optional)")
            continue
        try:
            c.chat_json(system="Reply with ok = true.", user="ping", schema=PING, name="ping", max_tokens=1000)
            print(f"{label:9} ok ({c.model})")
        except LLMError as exc:
            ok = False
            hint = " Add credit at https://openrouter.ai/credits" if "402" in str(exc) else ""
            print(f"{label:9} FAILED ({c.model}): {str(exc)[:200]}{hint}")

    if not s.database_url:
        print("database  not configured (optional; local files are used)")
    else:
        try:
            print(f"database  ok, {len(load_from_db(s.database_url).rules)} rules")
        except Exception as exc:  # noqa: BLE001 - any driver error is a finding
            ok = False
            print(f"database  FAILED ({type(exc).__name__}). On Supabase use the Session pooler string.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
