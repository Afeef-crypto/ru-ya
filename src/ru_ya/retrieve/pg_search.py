"""Postgres/pgvector retrieval — avoids loading the full corpus into RAM."""

from __future__ import annotations

from typing import Any

from ru_ya.config import get_settings
from ru_ya.ingest.embed import EmbeddingClient, HashEmbeddingClient
from ru_ya.ingest.normalize import normalize_arabic
from ru_ya.models.retrieval import MergedHit
from ru_ya.retrieve.excerpt_quality import is_usable_excerpt
from ru_ya.retrieve.merge import tier_boost


def _emb_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"


def pg_vector_search(
    query: str,
    *,
    embedder: EmbeddingClient | None = None,
    limit: int = 8,
    exclude_seed: bool = True,
) -> list[MergedHit]:
    settings = get_settings()
    if not settings.database_url:
        return []
    client = embedder or HashEmbeddingClient()
    q_emb = client.embed([normalize_arabic(query)])[0]
    lit = _emb_literal(q_emb)

    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError:
        return []

    sql = """
        select
            c.id::text as chunk_id,
            c.text_original,
            c.metadata,
            c.pageindex_path,
            c.topic_tags,
            d.author,
            d.title as document_title,
            d.reliability_tier,
            d.pending_scholar_review,
            cit.id::text as citation_id,
            cit.cite_key,
            cit.grade as hadith_grade,
            (1 - (c.embedding <=> %s::vector)) as semantic
        from chunks c
        join documents d on d.id = c.document_id
        left join citations cit on cit.id = c.citation_id
        where c.embedding is not null
          and (%s = false or d.title not ilike 'Seed %%')
        order by c.embedding <=> %s::vector
        limit %s
    """
    try:
        with psycopg.connect(
            settings.database_url, connect_timeout=30, row_factory=dict_row
        ) as conn:
            rows = conn.execute(
                sql, (lit, exclude_seed, lit, limit)
            ).fetchall()
    except Exception:  # noqa: BLE001
        return []

    hits = [_row_to_hit(row, query=query) for row in rows]
    return [h for h in hits if is_usable_excerpt(h.text_original)]


def pg_keyword_search(
    query: str,
    *,
    limit: int = 6,
    exclude_seed: bool = True,
) -> list[MergedHit]:
    settings = get_settings()
    if not settings.database_url or not query.strip():
        return []
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError:
        return []

    pattern = f"%{query.strip()[:80]}%"
    # Over-fetch then filter substring false-positives / OCR junk
    fetch_n = max(limit * 4, 20)
    sql = """
        select
            c.id::text as chunk_id,
            c.text_original,
            c.metadata,
            c.pageindex_path,
            c.topic_tags,
            d.author,
            d.title as document_title,
            d.reliability_tier,
            d.pending_scholar_review,
            cit.id::text as citation_id,
            cit.cite_key,
            cit.grade as hadith_grade,
            0.62::float8 as semantic
        from chunks c
        join documents d on d.id = c.document_id
        left join citations cit on cit.id = c.citation_id
        where c.embedding is not null
          and (%s = false or d.title not ilike 'Seed %%')
          and (c.text_original ilike %s or coalesce(c.text_normalized, '') ilike %s)
        order by
          case
            when d.collection ilike '%%Tabir%%' then 0
            when d.collection ilike '%%Commentar%%' then 1
            when d.collection ilike '%%Hadith%%' then 2
            else 3
          end,
          d.reliability_tier asc nulls last,
          length(c.text_original) desc
        limit %s
    """
    try:
        with psycopg.connect(
            settings.database_url, connect_timeout=30, row_factory=dict_row
        ) as conn:
            rows = conn.execute(
                sql, (exclude_seed, pattern, pattern, fetch_n)
            ).fetchall()
    except Exception:  # noqa: BLE001
        return []

    hits = [_row_to_hit(row, query=query) for row in rows]
    filtered = [
        h
        for h in hits
        if is_usable_excerpt(h.text_original)
        and contains_keyword(h.text_original, query.strip())
    ]
    return filtered[:limit]


def contains_keyword(text: str, keyword: str) -> bool:
    """Require keyword as a token-ish match, not a substring inside a longer word."""
    if not text or not keyword:
        return False
    if keyword.isascii():
        import re

        return re.search(rf"(?i)(?<![A-Za-z]){re.escape(keyword)}(?![A-Za-z])", text) is not None
    # Arabic / non-ascii: reject if Arabic letters immediately flank the match
    start = 0
    while True:
        idx = text.find(keyword, start)
        if idx < 0:
            return False
        before = text[idx - 1] if idx > 0 else " "
        after = text[idx + len(keyword)] if idx + len(keyword) < len(text) else " "
        def _ar_letter(ch: str) -> bool:
            return "\u0600" <= ch <= "\u06FF" and ch.isalpha()
        if not _ar_letter(before) and not _ar_letter(after):
            return True
        start = idx + 1


def _row_to_hit(row: dict[str, Any], *, query: str) -> MergedHit:
    meta = dict(row.get("metadata") or {})
    meta["document_title"] = row.get("document_title")
    meta["topic_tags"] = list(row.get("topic_tags") or meta.get("topic_tags") or [])
    semantic = float(row.get("semantic") or 0.0)
    semantic = max(0.0, min(1.0, semantic))
    return MergedHit(
        chunk_id=row["chunk_id"],
        source_scope="curated",
        text_original=row["text_original"] or "",
        score=0.0,
        semantic=semantic,
        tier_boost=tier_boost(row.get("reliability_tier")),
        pageindex_confidence=0.0,
        user_pref=0.0,
        reliability_tier=row.get("reliability_tier"),
        author=row.get("author"),
        citation_id=row.get("citation_id"),
        cite_key=row.get("cite_key"),
        hadith_grade=row.get("hadith_grade"),
        pending_scholar_review=bool(row.get("pending_scholar_review")),
        pageindex_path=row.get("pageindex_path"),
        metadata=meta,
        query=query,
    )
