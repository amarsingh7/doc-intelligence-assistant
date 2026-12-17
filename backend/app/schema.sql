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

-- Week 4: one embedding per chunk. 384 = the embedding model's vector size;
-- the app checks this at startup (app/db.py). ADD COLUMN IF NOT EXISTS
-- updates tables created before Week 4. Older chunks stay NULL (not searchable).
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS embedding vector(384);

-- Approximate nearest-neighbour index for cosine distance (<=>). The planner
-- decides per query: searches across all documents used it (EXPLAIN, Week 4);
-- searches within one document scanned that document's rows and sorted them (exact).
CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw
    ON chunks USING hnsw (embedding vector_cosine_ops);
