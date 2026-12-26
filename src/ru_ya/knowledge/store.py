"""Rule lookup by symbol. Authentic sources come from data/authentic, dream manuals from Postgres or data/rules."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ru_ya.config import get_settings
from ru_ya.knowledge.arabic import singular, tokens
from ru_ya.knowledge.books import BOOKS
from ru_ya.knowledge.rules import Rule, read_rules
from ru_ya.knowledge.scholars import Source, from_non_muslim, source_of
from ru_ya.knowledge.source_text import BookMeta
from ru_ya.knowledge.translate import attach, load
from ru_ya.knowledge.witness import assign_witnesses

log = logging.getLogger(__name__)


@dataclass
class RuleStore:
    rules: list[Rule]
    books: dict[str, BookMeta] = field(default_factory=lambda: dict(BOOKS))
    origin: str = "memory"
    translations: Path | None = None  # English made while reading is kept here, so each quotation is asked for once

    def __post_init__(self) -> None:
        self._by_name: dict[str, list[int]] = defaultdict(list)
        for i, rule in enumerate(self.rules):
            for key in {_key(n) for n in (rule.symbol, rule.symbol_ar, *rule.also)} - {""}:
                self._by_name[key].append(i)

    def lookup(self, names: list[str]) -> list[Rule]:
        """Rules whose symbol equals any of these English or Arabic names."""
        found: dict[int, None] = {}
        for name in names:
            for i in self._by_name.get(_key(name), ()):
                found[i] = None
        return [self.rules[i] for i in found]

    def vocabulary(self) -> list[str]:
        return list(self._by_name)

    def book(self, book_id: str) -> BookMeta:
        return self.books.get(book_id) or BookMeta(book_id, book_id, book_id, "", "", None, 6)

    def source(self, rule: Rule) -> Source:
        """School, rank and speaker of one interpretation."""
        return source_of(rule, self.book(rule.book_id))


_DEAD = ("dead person", "ميت", "deceased person", "dead man", "dead woman", "dead people", "corpse", "death", "موت",
         "dying")


def related(names: list[str]) -> list[str]:
    """Other names of the same manual entry. The manuals treat dying and the dead under one heading."""
    return list(_DEAD) if {_key(n) for n in names} & {_key(n) for n in _DEAD} else []


def _key(name: str) -> str:
    """Canonical index key: last-word plural and the Arabic article removed."""
    toks = tokens(name)
    if not toks:
        return ""
    if toks[-1].isascii():
        toks[-1] = singular(toks[-1])
    toks = [t[2:] if t.startswith("ال") and len(t) > 4 else t for t in toks]
    return " ".join(toks)


def load_store(*, database: bool = True) -> RuleStore:
    """The authentic sources, plus the dream manuals unless they are switched off."""
    settings = get_settings()
    authentic = [r for path in sorted(Path(settings.ruya_authentic_dir).glob("*.jsonl")) for r in read_rules(path)]
    if not authentic:
        log.error("No authentic rules in %s. Run scripts/build_authentic.py.", settings.ruya_authentic_dir)
    if not settings.ruya_use_manuals:
        return RuleStore(assign_witnesses(authentic), origin="files")
    manuals = _load_manuals(settings.database_url if database else None)
    translations = Path(settings.ruya_rules_dir) / "translations.json"
    # Rules built before these reports were excluded, and uploaded books, may still hold some.
    kept = [r for r in manuals.rules if not from_non_muslim(r)]
    rules = assign_witnesses(authentic + attach(kept, load(translations)))
    return RuleStore(rules, manuals.books, manuals.origin, translations)


def _load_manuals(url: str | None) -> RuleStore:
    """Postgres when it holds rules, otherwise local files. Failures are logged, never hidden."""
    if url:
        try:
            store = load_from_db(url)
            if store.rules:
                return store
            log.warning("DATABASE_URL has no rules yet; using local rule files")
        except Exception as exc:  # noqa: BLE001 - any driver error means "use files", loudly
            log.error("Rules could not be read from Postgres (%s); using local files", type(exc).__name__)
    return load_from_files(Path(get_settings().ruya_rules_dir))


def load_from_files(folder: Path) -> RuleStore:
    rules: list[Rule] = []
    books = dict(BOOKS)
    for path in sorted(folder.glob("*.jsonl")):
        rules += read_rules(path)
    for path in sorted(folder.glob("*.book.json")):
        meta = BookMeta(**json.loads(path.read_text(encoding="utf-8")))
        books.setdefault(meta.book_id, meta)  # the ranking in the code is the current one
    if not rules:
        log.error("No rules found in %s. Run scripts/build_rules.py first.", folder)
    return RuleStore(assign_witnesses(rules), books, origin="files")


def load_from_db(url: str) -> RuleStore:
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(url, connect_timeout=10, row_factory=dict_row) as conn:
        books = {
            r["book_id"]: BookMeta(**r["meta"])
            for r in conn.execute("select book_id, meta from rule_books")
            if r["book_id"] not in BOOKS  # the ranking in the code is the current one
        }
        rules = [Rule.model_validate(r["body"]) for r in conn.execute("select body from rules")]
    return RuleStore(assign_witnesses(rules), {**BOOKS, **books}, origin="postgres")


def save_to_db(url: str, meta: BookMeta, rules: list[Rule]) -> None:
    """Replace one book's rules in a single transaction."""
    import psycopg
    from psycopg.types.json import Jsonb

    with psycopg.connect(url, connect_timeout=30) as conn:
        conn.execute(
            "insert into rule_books (book_id, meta) values (%s, %s) "
            "on conflict (book_id) do update set meta = excluded.meta, updated_at = now()",
            (meta.book_id, Jsonb(asdict(meta))),
        )
        conn.execute("delete from rules where book_id = %s", (meta.book_id,))
        with conn.cursor() as cur:
            cur.executemany(
                "insert into rules (rule_id, book_id, symbol, symbol_ar, body) values (%s,%s,%s,%s,%s)",
                [(r.rule_id, r.book_id, r.symbol, r.symbol_ar, Jsonb(r.model_dump())) for r in rules],
            )
