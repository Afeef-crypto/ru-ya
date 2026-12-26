"""English for the Arabic quotations of scholars and dream books, so that every reference can be read."""

from __future__ import annotations

import hashlib
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ru_ya.knowledge.rules import Rule
from ru_ya.llm.client import LLMClient, LLMError

log = logging.getLogger(__name__)
BATCH = 20

SYSTEM = """You translate numbered sentences from classical Arabic books on dream interpretation into English.
- Translate the whole sentence faithfully and literally, in plain modern English. Leave nothing out, add nothing, do \
not explain or soften.
- "about" names the subject of the entry; use it when the Arabic only says "it" or "he". Someone who "sees" does so in \
a dream.
- Keep honorifics short: "ﷺ" for the Prophet. Put a quoted verse in quotation marks. Use "Allah".
- "تعبير", "تأويل", "يعبر بـ", "دل على" are about interpreting: "is interpreted as", "indicates".
Return one translation for every number."""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["translations"],
    "properties": {
        "translations": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["number", "english"],
                "properties": {"number": {"type": "integer"}, "english": {"type": "string"}},
            },
        }
    },
}


def key(quote: str) -> str:
    return hashlib.sha1(quote.encode()).hexdigest()[:16]


def load(path: Path) -> dict[str, str]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def attach(rules: list[Rule], done: dict[str, str]) -> list[Rule]:
    """Give rules without a published translation the machine one, where it exists."""
    return [
        r.model_copy(update={"quote_en": done[key(r.quote)], "machine_translated": True})
        if r.quote_en is None and key(r.quote) in done else r
        for r in rules
    ]


def translate(client: LLMClient, rules: list[Rule], path: Path, *, model: str | None = None, workers: int = 6) -> int:
    """Translate every quotation not yet in `path`, saving as it goes. Returns how many are still missing."""
    done = load(path)
    todo = {key(r.quote): r for r in rules if r.quote_en is None and key(r.quote) not in done}
    items = list(todo.items())
    batches = [items[i : i + BATCH] for i in range(0, len(items), BATCH)]

    def ask(batch: list[tuple[str, Rule]]) -> dict[str, str]:
        lines = [f"{n}. (about: {r.symbol}) {r.quote}" for n, (_, r) in enumerate(batch, 1)]
        try:
            raw = client.chat_json(
                system=SYSTEM, user="\n".join(lines), schema=SCHEMA, name="translate", max_tokens=8000, model=model
            )
        except LLMError as exc:
            log.error("Batch not translated: %s", exc)
            return {}
        return {
            batch[t["number"] - 1][0]: t["english"].strip()
            for t in raw.get("translations") or [] if 1 <= t["number"] <= len(batch) and t["english"].strip()
        }

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for got in pool.map(ask, batches):
            done |= got
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(done, ensure_ascii=False, indent=0), encoding="utf-8")
            tmp.replace(path)
    return sum(k not in done for k in todo)
