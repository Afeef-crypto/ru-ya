"""Build multilingual retrieval queries (EN + AR) for cross-lingual RAG."""

from __future__ import annotations

from ru_ya.models.dream import DreamGraph


def build_query_variants(graph: DreamGraph, *, narrative: str | None = None) -> list[str]:
    """
    Return deduped queries in the dream language plus light Arabic/English mirrors
    for key symbols so EN dreams can hit AR chunks (and vice versa).
    """
    queries: list[str] = []
    # Dream narrative first — drives relevance; avoid flooding with generic adab queries.
    if narrative:
        queries.append(narrative[:600])
        # Shorter window often matches better with hash / lexical search
        queries.append(narrative[:180])

    symbol_ar = {
        "snake": "حية ثعبان",
        "water": "ماء نهر بحر",
        "fire": "نار",
        "tree": "شجرة",
        "bird": "طائر عصفور",
        "house": "بيت منزل دار",
        "store": "سوق دكان متجر",
        "darkness": "ظلام ظلمة",
        "lost": "ضائع تائه حيران",
        "friends": "صديق أصدقاء زميل",
        "prophet": "النبي رسول الله",
        "marriage": "زواج نكاح",
        "family": "أهل أسرة",
        "child": "ولد طفل",
        "death": "موت ميت",
        "travel": "سفر",
        "gold": "ذهب",
        "money": "مال دراهم",
    }
    for symbol in graph.symbols:
        queries.append(symbol)
        queries.append(f"تفسير {symbol}")
        queries.append(f"رؤيا {symbol}")
        if symbol in symbol_ar:
            queries.append(symbol_ar[symbol])
            queries.append(f"تفسير {symbol_ar[symbol]}")
            queries.append(f"رؤيا {symbol_ar[symbol]}")
    for action in graph.actions:
        queries.append(action)
    for person in graph.people:
        if person.label and person.label != "person":
            queries.append(person.label)
    if graph.setting.day_night:
        queries.append(graph.setting.day_night)
        if graph.setting.day_night == "night":
            queries.append("ليل")
        if graph.setting.day_night == "day":
            queries.append("نهار")
    # Light taxonomy only as a backfill query (last), not the primary signal
    queries.append("أدب الرؤيا")

    seen: set[str] = set()
    out: list[str] = []
    for q in queries:
        q = (q or "").strip()
        if q and q not in seen:
            seen.add(q)
            out.append(q)
    return out
