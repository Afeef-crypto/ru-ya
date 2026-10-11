"""Curated PDF/text → extract → chunk → PageIndex → embed → Postgres."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ru_ya.ingest.chunk import TextChunk, chunk_by_logical_units
from ru_ya.ingest.embed_factory import get_embedding_client
from ru_ya.ingest.normalize import normalize_arabic
from ru_ya.ingest.pageindex_build import PageIndexTree, build_simple_tree_from_sections
from ru_ya.ingest.pdf_extract import extract_pdf


@dataclass
class IngestSpec:
    path: Path
    title: str
    author: str | None = None
    reliability_tier: int = 2
    collection: str | None = None
    lang: str = "ar"
    topic_tags: list[str] = field(default_factory=list)
    manhaj_tag: str | None = None
    death_year: int | None = None
    max_pages: int | None = None
    enable_ocr: bool = True
    build_pageindex: bool = True
    pageindex_page_threshold: int = 40


@dataclass
class IngestResult:
    title: str
    document_id: str | None
    pages_extracted: int
    chunks: int
    used_ocr: bool
    pageindex: bool
    warnings: list[str] = field(default_factory=list)
    embedding_backend: str = ""


def prepare_chunks_from_pdf(
    spec: IngestSpec,
    *,
    on_progress: Callable[[dict], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> tuple[list[TextChunk], PageIndexTree | None, list[str], bool]:
    extracted = extract_pdf(
        spec.path,
        max_pages=spec.max_pages,
        enable_ocr=spec.enable_ocr,
        on_progress=on_progress,
        should_cancel=should_cancel,
    )
    warnings = list(extracted.warnings)
    if not extracted.full_text.strip():
        return [], None, warnings + ["empty extract"], extracted.used_ocr

    # Prefer page-aware units for long books
    chunks: list[TextChunk] = []
    section_pairs: list[tuple[str, str]] = []
    for page in extracted.pages:
        if not page.text.strip():
            continue
        unit = chunk_by_logical_units(
            page.text,
            base_metadata={
                "topic_tags": spec.topic_tags,
                "page": page.page_number,
                "extract_source": page.source,
                "lang": spec.lang,
            },
        )
        for c in unit:
            c.pageindex_path = f"p.{page.page_number}"
            c.metadata["page"] = page.page_number
            chunks.append(c)
        section_pairs.append((f"Page {page.page_number}", page.text[:4000]))

    tree = None
    if spec.build_pageindex and (
        extracted.page_count >= spec.pageindex_page_threshold or len(section_pairs) >= 8
    ):
        # Cap PageIndex leaves for very large books
        pairs = section_pairs[:200]
        tree = build_simple_tree_from_sections(spec.title, pairs, description=spec.author or "")
        leaves = tree.roots[0].children if tree.roots else []
        for chunk, leaf in zip(chunks, leaves):
            chunk.pageindex_path = leaf.path
            chunk.metadata["pageindex_node_id"] = leaf.node_id

    # Ensure normalized text present
    for c in chunks:
        if not c.text_normalized:
            c.text_normalized = normalize_arabic(c.text_original)

    return chunks, tree, warnings, extracted.used_ocr


def upsert_document(
    *,
    spec: IngestSpec,
    chunks: list[TextChunk],
    tree: PageIndexTree | None,
    embeddings: list[list[float]],
    database_url: str,
) -> str:
    import psycopg
    from psycopg.types.json import Jsonb

    with psycopg.connect(database_url, connect_timeout=30) as conn:
        conn.execute("delete from documents where title = %s", (spec.title,))
        doc_id = conn.execute(
            """
            insert into documents (
                title, author, death_year, manhaj_tag, reliability_tier,
                collection, lang, pending_scholar_review, pageindex_tree, metadata
            ) values (%s,%s,%s,%s,%s,%s,%s,true,%s,%s)
            returning id
            """,
            (
                spec.title,
                spec.author,
                spec.death_year,
                spec.manhaj_tag,
                spec.reliability_tier,
                spec.collection,
                spec.lang,
                Jsonb(tree.to_dict()) if tree else None,
                Jsonb(
                    {
                        "topic_tags": spec.topic_tags,
                        "source_path": str(spec.path),
                    }
                ),
            ),
        ).fetchone()[0]

        for idx, (chunk, emb) in enumerate(zip(chunks, embeddings)):
            cite_key = f"{spec.collection or 'curated'}:{spec.path.stem}:{idx}"
            citation_id = conn.execute(
                """
                insert into citations (document_id, collection, cite_key, metadata)
                values (%s,%s,%s,%s)
                on conflict (cite_key) do update set document_id = excluded.document_id
                returning id
                """,
                (
                    doc_id,
                    spec.collection or "curated",
                    cite_key,
                    Jsonb({"page": chunk.metadata.get("page"), "title": spec.title}),
                ),
            ).fetchone()[0]
            emb_lit = "[" + ",".join(f"{x:.8f}" for x in emb) + "]"
            tags = chunk.metadata.get("topic_tags") or spec.topic_tags
            conn.execute(
                """
                insert into chunks (
                    document_id, citation_id, text_original, text_normalized,
                    embedding, metadata, pageindex_path, topic_tags
                ) values (%s,%s,%s,%s,%s::vector,%s,%s,%s)
                """,
                (
                    doc_id,
                    citation_id,
                    chunk.text_original,
                    chunk.text_normalized,
                    emb_lit,
                    Jsonb(chunk.metadata),
                    chunk.pageindex_path,
                    tags,
                ),
            )
        conn.commit()
        return str(doc_id)


def ingest_pdf(
    spec: IngestSpec,
    *,
    database_url: str,
    embedder: Any | None = None,
    on_progress: Callable[[dict], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> IngestResult:
    chunks, tree, warnings, used_ocr = prepare_chunks_from_pdf(
        spec,
        on_progress=on_progress,
        should_cancel=should_cancel,
    )
    if not chunks:
        return IngestResult(
            title=spec.title,
            document_id=None,
            pages_extracted=0,
            chunks=0,
            used_ocr=used_ocr,
            pageindex=False,
            warnings=warnings,
        )

    if should_cancel and should_cancel():
        from ru_ya.ingest.pdf_extract import OcrCancelled

        raise OcrCancelled("ingest cancelled before embed")

    if on_progress:
        on_progress(
            {
                "stage": "embed",
                "message": f"Embedding {len(chunks)} chunks…",
                "pages_done": len({c.metadata.get("page") for c in chunks}),
                "pages_total": len({c.metadata.get("page") for c in chunks}),
            }
        )

    client = embedder or get_embedding_client()
    texts = [c.text_normalized or normalize_arabic(c.text_original) for c in chunks]
    embeddings = client.embed(texts)

    if should_cancel and should_cancel():
        from ru_ya.ingest.pdf_extract import OcrCancelled

        raise OcrCancelled("ingest cancelled before DB write")

    if on_progress:
        on_progress({"stage": "db", "message": "Writing to database…"})

    doc_id = upsert_document(
        spec=spec,
        chunks=chunks,
        tree=tree,
        embeddings=embeddings,
        database_url=database_url,
    )
    return IngestResult(
        title=spec.title,
        document_id=doc_id,
        pages_extracted=len({c.metadata.get("page") for c in chunks}),
        chunks=len(chunks),
        used_ocr=used_ocr,
        pageindex=tree is not None,
        warnings=warnings,
        embedding_backend=type(client).__name__,
    )
