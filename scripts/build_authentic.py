#!/usr/bin/env python
"""Build the rules drawn from the Qur'an, the authentic Sunna and scholars who worked from them.

    python scripts/build_authentic.py            # check every quotation, then write data/authentic/*.jsonl

The notes in data/authentic/notes were written by reading the passages. This script finds each Arabic
quotation in the source edition and copies the edition's own wording. It also checks that a verse named
as evidence contains the words quoted from it. One quotation that cannot be found stops the build.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")

from ru_ya.knowledge.books import BOOKS
from ru_ya.knowledge.rules import Condition, Rule, write_rules
from ru_ya.knowledge.translate import attach, load

NOTES, OUT, CACHE = ROOT / "data/authentic/notes", ROOT / "data/authentic", ROOT / "data/books/authentic"
HADITH = "https://cdn.jsdelivr.net/gh/fawazahmed0/hadith-api@1/editions/{}.min.json"
QURAN = "https://api.alquran.cloud/v1/ayah/{}/editions/quran-uthmani,quran-simple-clean,en.sahih"
COLLECTIONS = {"bukhari": "Ṣaḥīḥ al-Bukhārī", "muslim": "Ṣaḥīḥ Muslim"}  # both agreed to be authentic
# Without vowels these spell two different things, so as a search name they would fetch the wrong rules.
AMBIGUOUS = {
    "برد": "hail / cold", "سبب": "rope / cause", "سكر": "drunkenness / sugar", "عقد": "necklace / contract",
    "عقاب": "eagle / punishment", "حب": "grain / love", "حمام": "pigeons / bathroom", "كرم": "vine / generosity",
    "قبلة": "qibla / kiss", "عالم": "scholar / world", "spring": "water / season", "chest": "box / body",
    "nail": "finger / iron",
}
FOLD = str.maketrans("أإآٱىةؤئ", "ااااييوي") | {ord("ة"): "ه", ord("ى"): "ي"}


def fetch(url: str, name: str) -> str:
    path = CACHE / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=120) as resp:
            path.write_bytes(resp.read())
    return path.read_text(encoding="utf-8")


class Text:
    """A source searched by its Arabic letters alone, so vowels, spacing and punctuation never matter."""

    def __init__(self, raw: str) -> None:
        self.raw, kept, self.at = raw, [], []
        for i, ch in enumerate(raw):
            if "\u0621" <= ch <= "\u064a" and ch != "\u0640":
                kept.append(ch.translate(FOLD))
                self.at.append(i)
        self.letters = "".join(kept)

    def find(self, quote: str) -> tuple[int, int] | None:
        """Offsets of a quotation. "A … B" means everything from A to the first B after it."""
        first, *rest = [Text(part).letters for part in quote.split("…")]
        start = self.letters.find(first)
        while start > 0 and self.at[start] == self.at[start - 1] + 1:  # mid-word: look further on
            start = self.letters.find(first, start + 1)
        if not first or start < 0:
            return None
        end = start + len(first)
        for part in rest:
            pos = self.letters.find(part, end)
            if not part or pos < 0:
                return None
            end = pos + len(part)
        stop = self.at[end - 1] + 1
        while stop < len(self.raw) and "\u064b" <= self.raw[stop] <= "\u0670":
            stop += 1  # the last letter's vowel signs
        if stop < len(self.raw) and "\u0621" <= self.raw[stop] <= "\u064a":
            return None  # stops inside a word
        closing = re.match(r"[}»)]", self.raw[stop:])
        stop += bool(closing)
        return self.at[start], stop


def read_openiti(raw: str) -> tuple[str, list[tuple[int, str]]]:
    """Plain text, and where each printed page ends in it."""
    body = re.sub(r"\bms\d+\b", " ", raw.split("#META#Header#End#", 1)[-1])
    body = re.sub(r"\n(?:~~|#+ ?\|*|\$)?", " ", body)
    text, ends, last = "", [], 0
    unnumbered: list[int] = []  # P000 marks a page break whose number was lost; count back from the next one
    for tag in re.finditer(r"PageV(\d+)P(\d+)", body):
        text += body[last : tag.start()]
        last = tag.end()
        if not int(tag[2]):
            unnumbered.append(len(text))
            continue
        volume, number = int(tag[1]), int(tag[2])
        ends += [(end, f"{volume}/{number - back}") for back, end in enumerate(reversed(unnumbered), 1)][::-1]
        ends.append((len(text), f"{volume}/{number}"))
        unnumbered = []
    return text + body[last:], ends


def notes(name: str) -> list[list[str]]:
    lines = (NOTES / f"{name}.txt").read_text(encoding="utf-8").splitlines()
    return [re.split(r"\s*\|\s*", line.strip()) for line in lines if line.strip() and not line.startswith("#")]


def verse(ref: str) -> dict[str, str]:
    data = json.loads(fetch(QURAN.format(ref), f"quran/{ref.replace(':', '_')}.json"))["data"]
    return {e["edition"]["identifier"]: e["text"].lstrip("\ufeff") for e in data}


def expand(refs: str) -> list[str]:
    out = []
    for ref in filter(None, re.split(r",\s*", refs)):
        sura, _, ayat = ref.partition(":")
        first, _, last = ayat.partition("-")
        out += [f"{sura}:{a}" for a in range(int(first), int(last or first) + 1)]
    return out


def rule(book: str, row: list[str], quote: str, page: str, **more) -> Rule:
    symbols, arabic, conditions, meaning, polarity, flags = row[:6]
    en, ar = ([x.strip() for x in cell.split(",") if x.strip()] for cell in (symbols, arabic))
    if clash := AMBIGUOUS.keys() & {*en, *ar}:
        raise ValueError(f"ambiguous search name: {', '.join(f'{c} ({AMBIGUOUS[c]})' for c in clash)}")
    signature = f"{symbols}|{conditions}|{meaning}|{page}"
    return Rule(
        rule_id=f"{book}-{hashlib.sha1(signature.encode()).hexdigest()[:8]}", book_id=book, page=page,
        quote=re.sub(r"\s+", " ", quote).strip(), symbol=en[0], symbol_ar=ar[0], also=en[1:] + ar[1:],
        conditions=[
            Condition(text=c, kind="action" if c.startswith("The dreamer ") else "attribute")
            for c in re.split(r"\s*;\s*", conditions) if c and not c.startswith("unless ")
        ],
        unless=[
            Condition(text=c.removeprefix("unless "))
            for c in re.split(r"\s*;\s*", conditions) if c.startswith("unless ")
        ],
        meaning=meaning, polarity=polarity, flags=flags.split(",") if flags else [], **more,
    )


def punctuate(english: str) -> str:
    """The data set drops the space after "Narrated X:" and the closing stop and quotation mark. No word is changed."""
    text = re.sub(r"\s+", " ", english).strip()
    text = re.sub(r'^([^:"]{3,90}):(?=\S)', r"\1: ", text)
    if text[-1] not in '."?!':
        text += "."
    return text + '"' * (text.count('"') % 2)


def main() -> int:
    problems: list[str] = []
    built: dict[str, list[Rule]] = {}

    built["quran"] = []
    for row in notes("quran"):
        refs = expand(row[6])
        text = [verse(r) for r in refs]
        built["quran"].append(rule(
            "quran", row, " ۝ ".join(t["quran-uthmani"] for t in text), "Qur'an " + ", ".join(refs),
            quote_en=" / ".join(t["en.sahih"] for t in text),
        ))

    hadith = {
        name: {
            lang: {h["hadithnumber"]: h for h in json.loads(fetch(HADITH.format(f"{lang}-{name}"), f"{lang}-{name}.json"))["hadiths"]}
            for lang in ("ara", "eng")
        }
        for name in COLLECTIONS
    }
    built["sunnah"] = []
    for row in notes("sunnah"):
        name, number = row[7].split(":")
        arabic = Text(re.sub(r"[\u200f\u200e]", "", hadith[name]["ara"][int(number)]["text"]))
        span = arabic.find(row[6])
        if span is None:
            problems.append(f"sunnah {row[7]}: {row[6]}")
            continue
        # The data set numbers Muslim's narrations one by one; books cite Fu'ad ʿAbd al-Baqi's numbers.
        printed = int(float(hadith[name]["eng"][int(number)]["arabicnumber"])) if name == "muslim" else number
        built["sunnah"].append(rule(
            "sunnah", row, arabic.raw[span[0] : span[1]], f"{COLLECTIONS[name]} {printed}",
            quote_en=punctuate(hadith[name]["eng"][int(number)]["text"]),
        ))

    for book, (begin, stop) in BOOKS_SPAN.items():
        if not (NOTES / f"{book}.txt").exists():  # they quote a non-commercial edition, so the repository lacks them
            print(f"{book}: no notes here, left out")
            continue
        text, ends = read_openiti(fetch(BOOKS[book].source_url, f"{book}.txt"))
        # Search the dream chapter only: short phrases recur elsewhere in fifteen volumes.
        a, b = text.index(begin), text.index(stop, text.index(begin))
        source, built[book] = Text(text[a:b]), []
        for row in notes(book):
            row += [""] * (8 - len(row))
            span = source.find(row[6])
            if span is None:
                problems.append(f"{book}: {row[6]}")
                continue
            quote = source.raw[span[0] : span[1]]
            page = next(label for end, label in ends if end > a + span[0])
            refs = expand(row[7])
            verses = Text(" ".join(verse(r)["quran-simple-clean"] for r in refs)).letters
            for part in re.findall(r"\{([^{}]{4,})", quote) if refs else []:
                if Text(part.split("…")[0]).letters not in verses:
                    problems.append(f"{book}: {row[7]} does not contain {part}")
            built[book].append(rule(book, row, quote, page, evidence="Qur'an " + ", ".join(refs) if refs else None))

    for book, rules in built.items():
        ids = [r.rule_id for r in rules]
        problems += [f"{book}: written twice: {r.symbol} -> {r.meaning}" for r in rules if ids.count(r.rule_id) > 1]
    if problems:
        print(f"{len(problems)} problems, nothing written:", *problems, sep="\n  ")
        return 1
    for book, rules in built.items():
        write_rules(OUT / f"{book}.jsonl", attach(rules, load(OUT / "translations.json")))
        print(f"{book:15} {len(rules):4} rules, {len({r.symbol for r in rules})} symbols")
    return 0


BOOKS_SPAN = {
    "baghawi": ("باب أقسام تأويل الرؤيا", "كتاب الاستئذان"),
    "ibn_qayyim_zad": ("ومن هاهنا دل لباس الحلي", "وفد طيئ"),
    "ibn_qayyim": ("السر في ضرب الأمثال", "تسوية الأحكام الشرعية بين المتماثلين"),
}

if __name__ == "__main__":
    raise SystemExit(main())
