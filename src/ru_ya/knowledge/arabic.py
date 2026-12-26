"""Arabic token matching that understands attached particles.

"الحية", "والحية" and "بالحية" all contain the word "حية"; "ناحية" does not.
Substring search gets both cases wrong, so matching is done per token.
"""

from __future__ import annotations

import re
from functools import lru_cache

from ru_ya.ingest.normalize import normalize_arabic

_TOKEN = re.compile(r"[\u0621-\u064A]+|[a-z0-9']+")
# Longest first. Applied only when at least two letters remain.
_PREFIXES = ("وبال", "فبال", "وكال", "وال", "فال", "بال", "كال", "ولل", "فلل", "لل", "ال",
             "وب", "ول", "فل", "فب", "و", "ف", "ب", "ل", "ك")
_SUFFIXES = ("هما", "كما", "تها", "ته", "هم", "هن", "ها", "نا", "كم", "ي", "ه", "ك")


_IRREGULAR = {
    "teeth": "tooth", "feet": "foot", "men": "man", "women": "woman", "children": "child", "mice": "mouse",
    "geese": "goose", "oxen": "ox", "wolves": "wolf", "knives": "knife", "loaves": "loaf", "calves": "calf",
}


def singular(word: str) -> str:
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    if len(word) < 4 or not word.endswith("s") or word.endswith(("ss", "us", "is")):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("sses", "xes", "ches", "shes")):
        return word[:-2]
    return word[:-1]


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(normalize_arabic(text).lower())


@lru_cache(maxsize=100_000)
def forms(token: str) -> frozenset[str]:
    """The token plus every reading with attached particles removed."""
    if token.isascii():
        return frozenset({token, singular(token)})
    stems = {token}
    for prefix in _PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 2:
            stems.add(token[len(prefix):])
    bases = set()
    for stem in stems:
        for suffix in _SUFFIXES:
            if stem.endswith(suffix) and len(stem) - len(suffix) >= 2:
                base = stem[: -len(suffix)]
                bases.add(base)
                if suffix.startswith("ت"):
                    bases.add(base + "ه")  # حيته -> حيه
    return frozenset(stems | bases)


def contains_term(text_tokens: list[str], term: str) -> bool:
    """True when every word of `term` appears consecutively, ignoring attached particles."""
    return bool(find_term(text_tokens, term))


def find_term(text_tokens: list[str], term: str) -> str:
    """The words of the text that match `term`, or an empty string."""
    want = tokens(term)
    if not want:
        return ""
    for i in range(len(text_tokens) - len(want) + 1):
        if all(_same(text_tokens[i + j], w) for j, w in enumerate(want)):
            return " ".join(text_tokens[i : i + len(want)])
    return ""


def _same(token: str, wanted: str) -> bool:
    if token == wanted or wanted in forms(token):
        return True
    return token.isascii() and bool(forms(token) & forms(wanted))
