-- Conditional interpretation rules extracted from the source books.
-- `body` is the full rule (see ru_ya.knowledge.rules.Rule); symbol columns are for inspection.

CREATE TABLE IF NOT EXISTS rule_books (
    book_id     TEXT PRIMARY KEY,
    meta        JSONB NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS rules (
    rule_id     TEXT PRIMARY KEY,
    book_id     TEXT NOT NULL REFERENCES rule_books(book_id) ON DELETE CASCADE,
    symbol      TEXT NOT NULL,
    symbol_ar   TEXT NOT NULL,
    body        JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS rules_book_idx ON rules (book_id);
CREATE INDEX IF NOT EXISTS rules_symbol_idx ON rules (symbol);
