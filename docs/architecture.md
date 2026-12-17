# Architecture

How the parts fit together, and what happens on each request. The diagrams are [Mermaid](https://mermaid.js.org/), which GitHub draws from the text below. Timings are measured on a laptop CPU (i3-1315U, no GPU); where they come from is linked.

## Components

```mermaid
flowchart LR
    app["Flutter app<br/>(web, Android, iOS)<br/>Bloc state"]

    subgraph compose["docker compose"]
        subgraph api["api container: FastAPI"]
            routes["Routes<br/>/documents /search /ask"]
            ingest["Ingestion<br/>PyMuPDF → clean → chunk"]
            embed["Embedder<br/>all-MiniLM-L6-v2, 384 dims<br/>(loaded once, in memory)"]
            rag["RAG<br/>prompt → answer → citations"]
        end
        db[("db container<br/>PostgreSQL 17 + pgvector<br/>documents, chunks + vectors,<br/>messages")]
        files[/"uploads volume<br/>{id}.pdf"/]
    end

    ollama["Ollama on the host<br/>llama3.2:3b"]

    app -- "HTTP + JSON" --> routes
    routes --> ingest --> embed
    routes --> rag
    rag --> embed
    ingest -- "one transaction" --> db
    ingest --> files
    rag -- "top 3 by cosine distance" --> db
    rag -- "POST /api/generate" --> ollama
```

- **Ingestion and question answering are separate.** A PDF is parsed, chunked and embedded once, on upload. A question only embeds the question and searches stored vectors.
- **The LLM sits behind `generate(prompt) -> str`** ([backend/llm.py](../backend/llm.py)). Moving to a hosted API means writing one class with that method.
- **The embedding model runs inside the API process.** Loading it takes seconds, so it loads once at startup. The Docker image already contains it, so the container needs no internet.
- **Ollama is not in Docker.** It runs on the host, which already has the 2 GB model and is where a GPU would be. The container reaches it at `host.docker.internal:11434`.

## Upload: `POST /documents`

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant A as API
    participant E as Embedder
    participant D as PostgreSQL
    participant F as uploads/

    C->>A: PDF (multipart)
    A->>A: read at most 20 MB + 1 byte (413 if bigger)<br/>check "%PDF-" header, open with PyMuPDF (400 if not a PDF)
    A->>A: text per page (ruled tables → one line per row,<br/>"Plan: Pro; Customers: 610") → clean → chunks of 800 chars,<br/>100 overlap, never across a page
    A->>E: all chunk texts (one batch)
    E-->>A: one 384-number vector per chunk
    Note over A,F: Slow work above, quick writes below
    A->>D: BEGIN; INSERT document; INSERT chunks + vectors
    A->>F: write {id}.pdf
    A->>D: COMMIT (any failure above rolls back the rows)
    A-->>C: 201 {id, pages, chunk_count, status}
```

- A scanned PDF has no text: it's stored with `status = "no_text"` and 0 chunks. There's no OCR.
- Measured in Week 7: 300-508 ms per sample PDF, of which embedding is 72-87% ([evaluation report](evaluation-report.md#6-latency)).

## Question: `POST /ask`

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant A as API
    participant E as Embedder
    participant D as PostgreSQL
    participant L as Ollama

    C->>A: {question, document_id}
    A->>E: embed the question (~14 ms)
    A->>D: 3 chunks closest by cosine distance (<=>), in this document (~1 ms)
    Note over A: database connection returned here,<br/>not held during generation
    A->>A: prompt: rules + numbered passages [1] [2] [3] with pages + question
    A->>L: generate (temperature 0, 4096-token context)
    L-->>A: "... [2]" or "I could not find this in the document." (~19 s median)
    A->>A: keep only [n] that point at a real passage
    A->>D: INSERT message (question, answer, citations)
    A-->>C: answer + citations (file, page, passage text, score)
```

- **"Not in the document"** is handled by the prompt, not by a similarity threshold. Week 4 measured that no threshold separates answerable from unanswerable questions.
- **Errors:**
  - Ollama down or too slow: `503` with the reason.
  - Document deleted while the answer was being written: `404`, and nothing is saved.
  - Anything unexpected: `500 {"detail", "request_id"}`.

## Data model

```mermaid
erDiagram
    documents ||--o{ chunks : "has (ON DELETE CASCADE)"
    documents ||--o{ messages : "has (ON DELETE CASCADE)"
    documents {
        uuid id PK
        text filename
        int size_bytes
        int page_count
        text status "ready or no_text"
        timestamptz created_at
    }
    chunks {
        bigint id PK
        uuid document_id FK
        int chunk_index "unique per document"
        int page_number
        text text
        vector embedding "vector(384), HNSW index, cosine"
    }
    messages {
        uuid id PK
        uuid document_id FK "NULL = asked across all documents"
        text question
        text answer
        bool found
        jsonb citations "copy of what the user was shown"
        timestamptz created_at
    }
```

Schema: [backend/app/schema.sql](../backend/app/schema.sql). It's applied at startup and is safe to run again.

## Delete: `DELETE /documents/{id}`

1. `DELETE FROM documents` in a transaction. `ON DELETE CASCADE` removes the document's chunks (and their vectors) and its chat history in the same statement.
2. After the commit, the PDF file is removed. Row first, file second: if removing the file fails, an unused file is left on disk. The opposite order could leave a row pointing to a missing file.
3. The HNSW index entries of the deleted vectors are cleaned up later by Postgres's autovacuum. Deleted rows are never returned before that.

## Logging and errors

Every request gets an 8-character id (or keeps a safe `X-Request-ID` sent by the caller). Every log line written while handling that request carries the id, and so does the response header. A route error nobody handled becomes `500 {"detail": "Internal server error.", "request_id": "…"}`. The traceback goes only to the log, found with `docker compose logs api | grep <id>`. Code: [backend/app/logs.py](../backend/app/logs.py).

## Where it runs

| Piece | Where | Data kept in |
|---|---|---|
| PostgreSQL + pgvector | `db` container, port 5432 | `pgdata` volume |
| API | `api` container, port 8000, non-root user | `uploads` volume (PDFs) |
| Embedding model | inside the API image (downloaded at build) | the image |
| LLM | Ollama on the host, port 11434 | Ollama's model folder |
| Flutter app | browser, emulator or phone | nothing; everything is on the server |
