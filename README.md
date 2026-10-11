# Ru-ya

Cite-or-abstain Islamic dream interpretation assistant: structured intake → hybrid retrieval (pgvector + PageIndex) → cross-source verification → confidence-scored conclusion with citations.

Dreams are **not retained by default** (24h purge). Interpretation is scholarly possibility, not prophecy. Source tiers stay `pending_scholar_review` until a qualified student of knowledge signs off.

## Repo layout

```
sql/            Postgres + pgvector migrations
src/ru_ya/      FastAPI + orchestrator + RAG modules
web/            Next.js intake UI
scripts/        migrate / seed / health checks
tests/          Unit + end-to-end fixture
```

Copy `.env.example` → `.env` and fill secrets locally (never commit `.env`).

## Quick start (API)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -e ".[dev]"
uvicorn ru_ya.api.main:app --reload --app-dir src
```

Health: `GET http://localhost:8000/health`

## Quick start (UI)

```bash
cd web
npm install
set NEXT_PUBLIC_API_BASE=http://localhost:8000/api/v1
npm run dev
```

## Ingest curated PDFs

```bash
# Dry-run extract (text layer; OCR if installed)
python scripts/ingest_pdf.py path\to\book.pdf --dry-run --max-pages 10

# Write into Supabase (embeddings: hash|bge-m3|api via RUYA_EMBEDDING_BACKEND)
python scripts/ingest_pdf.py path\to\book.pdf --tier 1 --author "al-Bukhari" --tags "taxonomy,ta'bir"

# Batch corpus folder
python scripts/ingest_corpus.py --max-pages 20 --limit 3
```

OCR for scanned Arabic books (optional extras):

```bash
pip install -e ".[ocr]"
# Also install system Tesseract with ara+eng and Poppler for pdf2image
```

Local multilingual embeddings:

```bash
pip install -e ".[embeddings]"
# set RUYA_EMBEDDING_BACKEND=bge-m3
```

## Fixture dream (offline)

```bash
python -m ru_ya.retrieve.demo_fixture
# or
pytest -q
```

## Stack (locked)

Next.js · FastAPI · PostgreSQL + pgvector · Redis · bge-m3 · PageIndex · OpenRouter · PDF OCR ingest.
