#!/usr/bin/env python
"""Create the rule tables in DATABASE_URL. Safe to run again: existing tables are left alone."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import psycopg

from ru_ya.config import get_settings


def main() -> int:
    url = get_settings().database_url
    if not url:
        print("DATABASE_URL is not set")
        return 2
    with psycopg.connect(url, connect_timeout=20) as conn:
        for path in sorted((ROOT / "sql").glob("*.sql")):
            print(f"applying {path.name}")
            conn.execute(path.read_text(encoding="utf-8"))
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
