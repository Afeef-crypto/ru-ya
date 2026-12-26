"""Split a section into numbered clauses.

The extractor refers to clauses by number, so every quotation shown to a user is a
slice of the book. The model never gets to retype, and therefore misquote, a source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import pairwise

from ru_ya.knowledge.source_text import Section

_SAW = r"(?:رأى|راى|رأي|رأت|رآ|رأوا)"
# "ومن شرب" is "and whoever drank"; before a noun, or these words, "من" means "from".
_NOT_WHOEVER = r"(?:أهل|تحت|كتاب|جلود|هذه|هذا|ذلك|معه|بيت|أجل|غير|كل|فوق|بين|بعد|قبل|عند|سبابته|تأمر)\w*\b"
_OPENER = re.compile(
    r"(?:(?<=\s)|(?<=^))(?="
    r"[\-(]*\s*(?:"
    rf"[وف]?من\s*\)?\s*{_SAW}"
    rf"|[وف]من\s+(?!ال|{_NOT_WHOEVER})\w{{2,}}"
    r"|[وف](?:إن|ان|إذا|اذا|متى|لو)\s"
    r"|[وف]?(?:أما|اما)\s"
    r"|وربما\s|وقيل\s|وقال\s|\(وقال\)|وكذلك\s"
    r"))"
)
_SENTENCE = re.compile(r"(?<=[.؟!])\s+")
_MIN_CHARS = 18
_MAX_CHARS = 700


@dataclass(frozen=True)
class Clause:
    index: int
    text: str
    page: str | None
    heading: str
    section: int
    turns: tuple[tuple[int, str], ...] = ()  # (offset in text, page) where the clause runs on to another page

    def page_of(self, words: str) -> str | None:
        """The page on which these words of the clause begin."""
        at = self.text.find(words)
        return next((page for offset, page in reversed(self.turns) if offset <= at), self.page)


def split_clauses(sections: list[Section]) -> list[Clause]:
    out: list[Clause] = []
    for s_idx, section in enumerate(sections):
        for start, end in _spans(section.text, section.breaks):
            raw = section.text[start:end]
            start += len(raw) - len(raw.lstrip())
            if text := raw.strip():
                turns = tuple((o - start, page) for o, page in section.page_starts if start < o < end)
                out.append(Clause(len(out), text, section.page_at(start), section.heading, s_idx, turns))
    return out


def _spans(text: str, breaks: list[int]) -> list[tuple[int, int]]:
    cuts = {0, len(text), *breaks}
    cuts.update(m.start() for m in _OPENER.finditer(text))
    cuts.update(m.end() for m in _SENTENCE.finditer(text))
    ordered = sorted(cuts)
    spans: list[tuple[int, int]] = []
    for start, end in pairwise(ordered):
        if spans and (end - start < _MIN_CHARS or spans[-1][1] - spans[-1][0] < _MIN_CHARS):
            spans[-1] = (spans[-1][0], end)
        else:
            spans.append((start, end))
    return [piece for span in spans for piece in _cap(text, *span)]


def _cap(text: str, start: int, end: int) -> list[tuple[int, int]]:
    pieces = []
    while end - start > _MAX_CHARS:
        cut = text.rfind(" ", start + _MAX_CHARS // 2, start + _MAX_CHARS)
        cut = cut if cut > 0 else start + _MAX_CHARS
        pieces.append((start, cut))
        start = cut
    pieces.append((start, end))
    return pieces
