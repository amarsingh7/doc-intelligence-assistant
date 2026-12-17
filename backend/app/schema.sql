-- Applied at app startup by app/db.py:init_schema(). Safe to run many times.

-- pgvector stores embeddings from Week 4. Enabled now to prove the database has it.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
    id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    filename    text        NOT NULL,
    size_bytes  integer     NOT NULL CHECK (size_bytes > 0),
    page_count  integer     NOT NULL CHECK (page_count > 0),
    status      text        NOT NULL DEFAULT 'uploaded',  -- 'ready' or 'no_text' since Week 3
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- One row per chunk (Week 3). Deleting a document deletes its chunks (ON DELETE CASCADE).
CREATE TABLE IF NOT EXISTS chunks (
    id           bigint  GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id  uuid    NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    chunk_index  integer NOT NULL,
    page_number  integer NOT NULL,
    text         text    NOT NULL,
    -- Also creates the index used to fetch a document's chunks in order.
    UNIQUE (document_id, chunk_index)
);
