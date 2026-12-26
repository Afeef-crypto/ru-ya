#!/usr/bin/env python
"""Check every citation against the downloaded editions, without a model and without the code that made it.

    python scripts/check_citations.py          # needs data/books (build_rules.py and build_authentic.py fetch them)

For each interpretation: are the quoted words in the book, letter for letter, and on the page named? For the Qur'an
and hadith: are they in that verse or narration, and does the English belong to it?
"""

from __future__ import annotations

import json
import re
import sys
from bisect import bisect_left
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")

from ru_ya.knowledge.rules import Rule
from ru_ya.knowledge.store import load_store

BOOKS = ROOT / "data/books"
_LETTER = re.compile(r"[\u0621-\u063a\u0641-\u064a\u0671]")
_VERSES = re.compile(r"(\d+):(\d+)(?:-(\d+))?")


def letters(text: str) -> str:
    return "".join(_LETTER.findall(text))


def words(english: str) -> str:
    """Letters and digits only, so that spacing and punctuation may differ."""
    return re.sub(r"\W", "", english)


class Edition:
    """The letters of a book, and where in them each printed page ends."""

    def __init__(self, path: Path) -> None:
        body = path.read_text(encoding="utf-8").split("#META#Header#End#", 1)[-1]
        body = re.sub(r"\[\s*ص\s*\d+\s*\]", " ", body)
        self.text, self.ends, self.pages = "", [], []
        parts, length, last, lost = [], 0, 0, 0
        for tag in re.finditer(r"PageV(\d+)P(\d+)", body):
            part = letters(body[last : tag.start()])
            parts.append(part)
            length, last = length + len(part), tag.end()
            volume, page = int(tag[1]), int(tag[2])
            if not page and self.pages:  # a break whose number was lost: counted back from the next one
                lost += 1
            self.ends.append(length)
            self.pages.append((volume, page))
            if page and lost:
                for back in range(1, lost + 1):
                    self.pages[-1 - back] = (volume, page - back)
                lost = 0
        self.text = "".join(parts) + letters(body[last:])

    def pages_of(self, quote: str) -> set[tuple[tuple[int, int], tuple[int, int]]]:
        """(first page, last page) of every place the quotation stands. "A … B" is A, then B after it."""
        first, *rest = [p for p in (letters(x) for x in quote.split("…")) if p]
        found, start = set(), self.text.find(first)
        while start >= 0:
            end = start + len(first)
            for part in rest:
                at = self.text.find(part, end)
                if at < 0:
                    return found
                end = at + len(part)
            found.add((self._page(start), self._page(end - 1)))
            start = self.text.find(first, start + 1)
        return found

    def _page(self, offset: int) -> tuple[int, int]:
        return self.pages[min(bisect_left(self.ends, offset + 1), len(self.pages) - 1)]


def cited(page: str) -> tuple[int, int]:
    volume, _, number = page.rpartition("/")
    return int(volume or 1), int(number)


def check_book(rule: Rule, edition: Edition) -> str:
    places = edition.pages_of(rule.quote)
    if not places:
        return "words not found"
    page = cited(rule.page)
    if any(page == first for first, _ in places):
        return "ok"
    return "wrong page"


def check_quran(rule: Rule) -> str:
    arabic, english = "", ""
    for sura, first, last in _VERSES.findall(rule.page):
        for ayah in range(int(first), int(last or first) + 1):
            data = json.loads((BOOKS / f"authentic/quran/{sura}_{ayah}.json").read_text(encoding="utf-8"))["data"]
            texts = {e["edition"]["identifier"]: e for e in data}
            assert texts["en.sahih"]["surah"]["number"] == int(sura) and texts["en.sahih"]["numberInSurah"] == ayah
            arabic += texts["quran-uthmani"]["text"]
            english += texts["en.sahih"]["text"]
    if letters(rule.quote) != letters(arabic):
        return "words not found"
    return "ok" if words(rule.quote_en) == words(english) else "English differs"


def check_hadith(rule: Rule, collections: dict) -> str:
    name, number = ("muslim" if "Muslim" in rule.page else "bukhari"), rule.page.split()[-1]
    arabic, english = collections[name]
    field = "arabicnumber" if name == "muslim" else "hadithnumber"
    same = [n for n, h in english.items() if str(h.get(field)).split(".")[0] == number]
    with_words = [n for n in same if letters(rule.quote) in letters(arabic[n]["text"])]
    if not with_words:
        return "words not found"
    same_words = [n for n in with_words if words(english[n]["text"]) == words(rule.quote_en)]
    return "ok" if same_words else "English differs"


def main() -> int:
    collections = {
        name: tuple(
            {h["hadithnumber"]: h for h in json.loads(
                (BOOKS / f"authentic/{lang}-{name}.json").read_text(encoding="utf-8"))["hadiths"]}
            for lang in ("ara", "eng"))
        for name in ("bukhari", "muslim")
    }
    editions: dict[str, Edition] = {}
    results: dict[str, Counter[str]] = {}
    for rule in load_store(database=False).rules:
        if rule.book_id == "quran":
            result = check_quran(rule)
        elif rule.book_id == "sunnah":
            result = check_hadith(rule, collections)
        else:
            path = next((p for p in (BOOKS / f"{rule.book_id}.txt", BOOKS / f"authentic/{rule.book_id}.txt")
                         if p.exists()), None)
            if path is None:
                result = "edition not downloaded"
            else:
                if rule.book_id not in editions:
                    editions[rule.book_id] = Edition(path)
                result = check_book(rule, editions[rule.book_id])
        results.setdefault(rule.book_id, Counter())[result] += 1
        if result != "ok" and results[rule.book_id][result] <= 5:
            print(f"{result}: {rule.rule_id} ({rule.page}) {rule.quote[:110]}")
    good, total = sum(c["ok"] for c in results.values()), sum(c.total() for c in results.values())
    for book, counts in results.items():
        print(f"{book:15} {counts['ok']}/{counts.total()}  {dict(counts - Counter(ok=counts['ok']))}")
    print(f"{good}/{total} citations correct ({good / total:.1%})")
    return 0 if good == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
