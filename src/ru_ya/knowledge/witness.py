"""Find passages that books copied from one another.

Dream manuals transmit each other's text. If three books carry the same sentence, that is
one witness repeated, not three scholars agreeing, and it must not raise confidence.
"""

from __future__ import annotations

from collections import defaultdict

from ru_ya.knowledge.arabic import tokens
from ru_ya.knowledge.rules import Rule

_SHINGLE = 3
_OVERLAP = 0.5
_MAX_POSTING = 60  # a shingle this common is a stock phrase, not evidence of copying


def assign_witnesses(rules: list[Rule]) -> list[Rule]:
    quotes = sorted({r.quote for r in rules})
    shingles = [_shingles(q) for q in quotes]
    postings: dict[tuple[str, ...], list[int]] = defaultdict(list)
    for i, grams in enumerate(shingles):
        for gram in grams:
            postings[gram].append(i)

    parent = list(range(len(quotes)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    shared: dict[tuple[int, int], int] = defaultdict(int)
    for ids in postings.values():
        if 1 < len(ids) <= _MAX_POSTING:
            for a_pos, a in enumerate(ids):
                for b in ids[a_pos + 1 :]:
                    shared[(a, b)] += 1
    for (a, b), count in shared.items():
        smaller = min(len(shingles[a]), len(shingles[b]))
        if smaller >= 3 and count / smaller >= _OVERLAP:
            parent[find(a)] = find(b)

    cluster = {q: f"w{find(i)}" for i, q in enumerate(quotes)}
    return [r.model_copy(update={"witness_id": cluster[r.quote]}) for r in rules]


def independent_books(rules: list[Rule]) -> int:
    """How many independent witnesses back these rules: books, minus those sharing text."""
    books = sorted({r.book_id for r in rules})
    parent = {b: b for b in books}

    def find(b: str) -> str:
        while parent[b] != b:
            b = parent[b]
        return b

    by_witness: dict[str, set[str]] = defaultdict(set)
    for r in rules:
        if r.witness_id:
            by_witness[r.witness_id].add(r.book_id)
    for group in by_witness.values():
        first, *rest = sorted(group)
        for other in rest:
            parent[find(other)] = find(first)
    return len({find(b) for b in books})


def _shingles(quote: str) -> frozenset[tuple[str, ...]]:
    toks = tokens(quote)
    return frozenset(tuple(toks[i : i + _SHINGLE]) for i in range(len(toks) - _SHINGLE + 1))
