"""What Ru-ya reads from: every source with its school, rank, edition and number of interpretations."""

from __future__ import annotations

from collections import Counter, defaultdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ru_ya.api.deps import get_orchestrator
from ru_ya.knowledge.books import BOOKS, RANKING_BASIS, SCHOOLS
from ru_ya.knowledge.rules import Rule
from ru_ya.orchestrator.session import SessionOrchestrator

router = APIRouter(prefix="/sources", tags=["sources"])


class Reported(BaseModel):
    who: str
    interpretations: int


class SourceInfo(BaseModel):
    book_id: str
    rank: int
    school: str
    school_label: str
    author_en: str
    died_hijri: int | None
    title_en: str
    title: str
    genre: str
    edition: str | None
    author_note: str | None
    attribution_note: str | None
    license: str | None
    source_url: str | None
    interpretations: int  # 0: known, but not read yet
    examples: int  # of those, answers given to one dreamer
    symbols: int
    reported: list[Reported]  # whom the book quotes, most quoted first


class SourceList(BaseModel):
    total: int
    ranking_basis: str
    sources: list[SourceInfo]


@router.get("", response_model=SourceList)
def list_sources(orch: SessionOrchestrator = Depends(get_orchestrator)) -> SourceList:
    store = orch.rules
    by_book: dict[str, list[Rule]] = defaultdict(list)
    for rule in store.rules:
        by_book[rule.book_id].append(rule)
    out = []
    for book_id in dict.fromkeys([*BOOKS, *by_book]):
        book, rules = store.book(book_id), by_book[book_id]
        sources = [store.source(r) for r in rules]
        quoted = Counter(s.reported_from for s in sources if s.reported_from)
        out.append(SourceInfo(
            book_id=book_id, rank=book.reliability_tier, school=book.school, school_label=SCHOOLS[book.school],
            author_en=book.author_en, died_hijri=book.death_year_hijri, title_en=book.title_en, title=book.title,
            genre=book.genre, edition=book.edition, author_note=book.author_note,
            attribution_note=book.attribution_note, license=book.license, source_url=book.source_url,
            interpretations=len(rules), examples=sum(s.one_dreamer for s in sources),
            symbols=len({r.symbol for r in rules}),
            reported=[Reported(who=who, interpretations=n) for who, n in quoted.most_common(6)],
        ))
    return SourceList(
        total=len(store.rules), ranking_basis=RANKING_BASIS, sources=sorted(out, key=lambda s: s.rank)
    )
