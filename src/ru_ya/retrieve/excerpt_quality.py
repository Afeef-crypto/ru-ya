"""Shared excerpt cleaning / quality gates for retrieval and conclusion UI."""

from __future__ import annotations

import re

_AR = re.compile(r"[\u0600-\u06FF]")
_LATIN_WORD = re.compile(r"\b[A-Za-z]{2,}\b")
# OCR debris often looks like short Latin tokens inside Arabic: valley, Spall, AVY
_OCR_LATIN_JUNK = re.compile(
    r"(?<![A-Za-z])(?:[A-Za-z]{1,5}|AVY|Lab|Moss|Palas|Spall|valley|obs|deb|clas|cael|cps|cbs|Magi|Lill)(?![A-Za-z])"
)
_PAGE_MARK = re.compile(r"\(?\s*\d+\s*/\s*\d+\s*\)?")
_MULTI_SPACE = re.compile(r"\s+")
_SENTENCE_END = re.compile(r"([.!?؟。][\"'»\)]?\s+)|(\n+)")


def arabic_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha() or "\u0600" <= c <= "\u06FF"]
    if not letters:
        return 0.0
    ar = sum(1 for c in letters if "\u0600" <= c <= "\u06FF")
    return ar / len(letters)


def is_mostly_arabic(text: str) -> bool:
    return arabic_ratio(text) >= 0.45


def is_mostly_english(text: str) -> bool:
    return arabic_ratio(text) < 0.25 and bool(_LATIN_WORD.search(text or ""))


def clean_excerpt(text: str) -> str:
    """Light cleanup for display — strip common OCR debris without inventing words."""
    t = (text or "").strip()
    if not t:
        return ""
    # Collapse spaced Arabic letters: "ا ل م ا ء" → keep as-is if rare; drop extreme runs
    t = re.sub(r"((?:[\u0600-\u06FF]\s+){6,}[\u0600-\u06FF])", " ", t)
    if is_mostly_arabic(t):
        # Remove short Latin OCR junk inside Arabic passages
        t = _OCR_LATIN_JUNK.sub(" ", t)
        t = _PAGE_MARK.sub(" ", t)
        # Lone Latin letters / digit-slash noise
        t = re.sub(r"(?<![A-Za-z])[A-Za-z](?![A-Za-z])", " ", t)
        t = re.sub(r"\b\d{1,4}\s*/\s*\d{1,4}\b", " ", t)
    t = _MULTI_SPACE.sub(" ", t).strip(" ·|-–—")
    return t


def ocr_junk_ratio(text: str) -> float:
    """Fraction of tokens that look like OCR debris (high → unusable)."""
    tokens = (text or "").split()
    if not tokens:
        return 1.0
    junk = 0
    for w in tokens:
        core = re.sub(r"[\u064B-\u065F\u0670\W_]", "", w)
        if not core:
            junk += 1
            continue
        if is_mostly_arabic(text):
            # Latin token inside Arabic blob
            if re.fullmatch(r"[A-Za-z]{1,6}", core):
                junk += 1
                continue
            if re.fullmatch(r"\d{1,4}", core):
                junk += 1
                continue
        # Spaced single letters already counted via short core
        if len(core) <= 1:
            junk += 1
    return junk / len(tokens)


_BIBLIO_MARKERS = re.compile(
    r"(دار الكتب|مؤسسة|تحقيق|الطبعة|الطبعي|مكتبة|نشر|للطباعة|بيروت|القاهرة|"
    r"الضعفاء والمتروكين|ابن الجوزي؛|ISBN|www\.|http|"
    r"ed\.|edition|publisher|press\b|vol\.|pp\.)",
    re.I,
)


def is_bibliographic_junk(text: str) -> bool:
    """Title pages / publisher imprints are not interpretive evidence."""
    t = clean_excerpt(text)
    if not t:
        return True
    if _BIBLIO_MARKERS.search(t) and len(t) < 220:
        return True
    # Mostly punctuation / semicolon-separated citation strings
    if t.count("؛") >= 2 and len(t) < 180:
        return True
    if t.count(";") >= 3 and arabic_ratio(t) < 0.35:
        return True
    return False


def is_usable_excerpt(text: str) -> bool:
    """Drop broken OCR / spaced-letter garbage that looks like content but isn't."""
    raw = (text or "").strip()
    if not raw:
        return False
    if is_bibliographic_junk(raw):
        return False
    # Reject on the raw blob first — cleaning can hide how damaged the OCR is.
    if ocr_junk_ratio(raw) > 0.22 and is_mostly_arabic(raw):
        return False
    t = clean_excerpt(raw)
    if len(t) < 40:
        return False
    letters = [c for c in t if c.isalpha() or "\u0600" <= c <= "\u06FF"]
    if len(letters) < 25:
        return False
    tokens = t.split()
    if not tokens:
        return False
    singles = 0
    for w in tokens:
        core = re.sub(r"[\u064B-\u065F\u0670]", "", w)
        if len(core) <= 1:
            singles += 1
    if singles / len(tokens) > 0.40:
        return False
    if re.search(r"(?:[\u0600-\u06FF]\s+){8,}[\u0600-\u06FF]", t):
        return False
    if ocr_junk_ratio(t) > 0.28:
        return False
    # Index / TOC style: lots of numbers, little prose
    digits = sum(1 for c in t if c.isdigit())
    if digits / max(len(t), 1) > 0.22 and len(tokens) < 40:
        return False
    return True


def snip_at_boundary(text: str, *, limit: int = 420) -> str:
    """Truncate near a sentence / clause boundary instead of mid-word."""
    cleaned = _MULTI_SPACE.sub(" ", (text or "").strip())
    if len(cleaned) <= limit:
        return cleaned
    window = cleaned[: limit + 40]
    # Prefer last sentence end before limit
    best = -1
    for m in _SENTENCE_END.finditer(window):
        end = m.end()
        if end <= limit:
            best = end
    if best >= int(limit * 0.55):
        return window[:best].rstrip() + "…"
    # Fall back to last space / Arabic comma
    cut = cleaned[:limit]
    for sep in ("،", ",", ";", "؛", " "):
        idx = cut.rfind(sep)
        if idx >= int(limit * 0.55):
            return cut[: idx + (0 if sep == " " else 1)].rstrip() + "…"
    return cut.rstrip() + "…"


def english_surface_gloss(text: str) -> str | None:
    """If the passage already has readable English, surface a short gloss."""
    cleaned = clean_excerpt(text)
    if not cleaned:
        return None
    if is_mostly_english(cleaned):
        return snip_at_boundary(cleaned, limit=280)
    # Mixed: pull longest English-looking spans
    spans = re.findall(r"[A-Za-z][A-Za-z0-9,'\"()\-–—\s]{24,}", cleaned)
    if not spans:
        return None
    spans.sort(key=len, reverse=True)
    return snip_at_boundary(spans[0].strip(), limit=220)
