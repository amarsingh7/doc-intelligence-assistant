-- Applied at app startup by app/db.py:init_schema(). Safe to run many times.

-- pgvector stores embeddings from Week 4. Enabled now to prove the database has it.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
    id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    filename    text        NOT NULL,
    size_bytes  integer     NOT NULL CHECK (size_bytes > 0),
    page_count  integer     NOT NULL CHECK (page_count > 0),
    status      text        NOT NULL DEFAULT 'uploaded',
    created_at  timestamptz NOT NULL DEFAULT now()
);
