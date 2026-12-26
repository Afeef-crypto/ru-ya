"""Last pass over a book's extracted rules: every quotation must show what it proves, every rule must stand alone."""

from __future__ import annotations

import re

from ru_ya.knowledge.extract import clause_index, names_symbol
from ru_ya.knowledge.rules import Rule
from ru_ya.knowledge.scholars import from_non_muslim
from ru_ya.knowledge.segment import Clause

# Clauses of Fath al-Bari that retell the Prophet's own dreams. data/authentic already has their meanings.
_RETOLD = {"fath": {27, 203, 338, 339, 392, 399, 410}}
_POINTS_ELSEWHERE = re.compile(
    r"\b(?:those|(?:was|were)) mentioned\b|\baforementioned\b|\bindicated by them\b|\bopposite of (?:all )?that\b|"
    r"\bwhat fire signifies\b|\bexcess of (?:blood|phlegm|\w+ bile)\b", re.IGNORECASE)
_VAGUE = re.compile(r"\bcontrary manner\b|\bin a certain (?:state|condition)\b|\bis seen in a dream$", re.IGNORECASE)
_LIKEWISE = re.compile(r"^\W*[وف]?(?:مثله|كذلك)\s")
_EDITORS_NUMBER = re.compile(r"^\s*\[\d+\]\s*(?:فصل\s*:?)?\s*|\s*\[\d+\]\s*(?:فصل\s*:?)?\s*$")
_NEXT_TOPIC = re.compile(r"\s(?=و?ذكر فيه حديث|قوله باب|قال أهل التعبير)")


def tidy(rules: list[Rule], clauses: list[Clause]) -> list[Rule]:
    by_index = {c.index: c for c in clauses}
    out = []
    for rule in rules:
        i = clause_index(rule)
        if i in _RETOLD.get(rule.book_id, ()) or _POINTS_ELSEWHERE.search(rule.meaning):
            continue
        if from_non_muslim(rule) or any(_VAGUE.search(c.text) for c in rule.conditions):
            continue
        quote, page = rule.quote, rule.page
        if _LIKEWISE.match(quote):
            # "Another said the same; I answered..." proves nothing without the dream it refers to.
            root = i - 1
            while root in by_index and _LIKEWISE.match(by_index[root].text):
                root -= 1
            if root not in by_index:
                continue
            quote = f"{_EDITORS_NUMBER.sub('', by_index[root].text)} … {quote}"
            page = by_index[root].page
        parts = _NEXT_TOPIC.split(quote)
        if len(parts) > 1:
            quote = next((p for p in parts if names_symbol(p, rule.symbol_ar)), quote)
        out.append(rule.model_copy(update={"quote": _EDITORS_NUMBER.sub("", quote).strip(), "page": page}))
    return out
