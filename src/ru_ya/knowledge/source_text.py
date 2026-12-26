"""Readers that turn a digital book into sections of clean text with page numbers."""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass, field


@dataclass(frozen=True)
class BookMeta:
    book_id: str
    title: str
    title_en: str
    author: str
    author_en: str
    death_year_hijri: int | None = None
    reliability_tier: int = 2
    attribution_note: str | None = None
    license: str | None = None
    source_url: str | None = None
    school: str = "unverified"  # a key of books.SCHOOLS
    author_note: str | None = None  # what the classification rests on
    genre: str = "dream manual"
    paragraphs: bool = False  # the edition starts each entry on a new line
    span: tuple[str, str] | None = None  # read only from the first text to the second: a chapter of a larger work
    edition: str | None = None  # whose page numbers are cited
    volumes: int = 1

    def locate(self, page: str | None) -> str | None:
        """The place a reader can look up: "vol. 12, p. 220", or the verse or hadith number as it stands."""
        if not page or self.school == "revelation":
            return page
        volume, _, number = page.rpartition("/")
        return f"vol. {volume}, p. {number}" if volume and self.volumes > 1 else f"p. {number}"

    def link(self, page: str | None) -> str | None:
        """Where the verse or hadith can be read online."""
        if verse := re.match(r"Qur'an (\d+:\d+)", page or ""):
            return f"https://quran.com/{verse[1]}"
        if hadith := re.match(r"Ṣaḥīḥ (al-Bukhārī|Muslim) (\d+)", page or ""):
            return f"https://sunnah.com/{'muslim' if hadith[1] == 'Muslim' else 'bukhari'}:{hadith[2]}"
        return None


@dataclass
class Section:
    heading: str
    text: str
    # (offset in text, page label) in ascending offset order
    page_starts: list[tuple[int, str]] = field(default_factory=list)
    breaks: list[int] = field(default_factory=list)  # offsets where a new paragraph starts

    def page_at(self, offset: int) -> str | None:
        idx = bisect_right([o for o, _ in self.page_starts], offset) - 1
        return self.page_starts[idx][1] if idx >= 0 else None


_PAGE = re.compile(r"PageV(\d+)P(\d+)")
_MILESTONE = re.compile(r"\bms\d+\b")
# al-Nabulsi's dictionary marks each entry inline: "- ( طين ) هو في المنام ..."
_HEADWORD = re.compile(r"-\s*\(\s*(?![وف]?(?:من|قيل|قال|إن|ان|أما|إذا)\s)([\u0621-\u064A][\u0621-\u064A ]{1,38}?)\s*\)")
_SPACE = re.compile(r"\s+")
_INLINE_PAGE = re.compile(r"\[\s*ص\s*\d+\s*\]")
_BRACKETED_OPENER = re.compile(r"\(\s*([وف]?(?:من\s+ر[أا]\w+|قيل|قال))\s*\)")
_LIST_DASH = re.compile(r"(?:(?<=\s)|^)-+\s*(?=[\u0621-\u064A])")


def read_openiti(raw: str, *, paragraphs: bool = False) -> list[Section]:
    """Parse OpenITI mARkdown. A PageVxxPyyy tag closes the page that precedes it."""
    body = raw.split("#META#Header#End#", 1)[-1]
    body = _MILESTONE.sub(" ", body).replace("\n~~", " ")

    body = _HEADWORD.sub(lambda m: f"\n### {m.group(1)}\n{m.group(1)} ", body)

    pages = [(m.start(), _page_label(m)) for m in _PAGE.finditer(body)]
    page_ends = [p for p, _ in pages]

    def label_for(pos: int) -> str | None:
        i = bisect_right(page_ends, pos)
        return pages[i][1] if i < len(pages) else (pages[-1][1] if pages else None)

    sections: list[Section] = []
    heading: str = ""
    parts: list[str] = []
    starts: list[tuple[int, str]] = []
    breaks: list[int] = []
    length = 0

    def flush() -> None:
        nonlocal parts, starts, breaks, length
        if parts:
            sections.append(Section(heading, " ".join(parts), starts, breaks))
        parts, starts, breaks, length = [], [], [], 0

    pos = 0
    after_page = False  # the line after a page mark continues the sentence before it
    for line in body.split("\n"):
        start, pos = pos, pos + len(line) + 1
        if line.startswith("### "):
            flush()
            heading = _clean(re.sub(r"^###\s*[|$\s]*", "", line))
            continue
        if paragraphs and parts and line.startswith("# ") and not after_page and "PageV" not in line[:8]:
            breaks.append(length + 1)
        after_page = bool(_PAGE.search(line)) and not _clean(_PAGE.sub("", line).strip("# "))
        # A line may hold several pages; keep each page's text separate for the page map.
        cursor = 0
        for piece in _PAGE.split(line)[::3]:
            at = line.find(piece, cursor) if piece else cursor
            cursor = at + len(piece)
            text = _clean(piece.lstrip("# "))
            if not text:
                continue
            page = label_for(start + at)
            if page and (not starts or starts[-1][1] != page):
                starts.append((length + (1 if parts else 0), page))
            length += len(text) + (1 if parts else 0)
            parts.append(text)
    flush()
    return sections


def read_pages(pages: list[tuple[int, str]]) -> list[Section]:
    """Sections from extracted PDF pages: one continuous text with a page map."""
    parts: list[str] = []
    starts: list[tuple[int, str]] = []
    length = 0
    for number, text in pages:
        cleaned = _clean(text)
        if not cleaned:
            continue
        starts.append((length + (1 if parts else 0), str(number)))
        length += len(cleaned) + (1 if parts else 0)
        parts.append(cleaned)
    return [Section("", " ".join(parts), starts)] if parts else []


def _page_label(match: re.Match[str]) -> str:
    vol, page = int(match.group(1)), int(match.group(2))
    return f"{vol}/{page}" if vol else str(page)


def _clean(text: str) -> str:
    """Drop typesetting marks only; the wording is never altered."""
    text = _INLINE_PAGE.sub(" ", text)
    text = _BRACKETED_OPENER.sub(r"\1", text)
    text = _LIST_DASH.sub("", text)
    return _SPACE.sub(" ", text).strip()
