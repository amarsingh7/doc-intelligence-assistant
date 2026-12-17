# Progress: RAG Document Intelligence Assistant

Current week: 4 code complete (2026-12-17), not committed; Week 5 next. Weeks 1-3 done and committed. Started 2026-11-18 (about 3 weeks behind the original plan), but ahead of the compressed plan below, which had Week 4 in Dec 23-29.

## Environment
- OS: Windows (Git Bash / MINGW64)
- Python version: 3.14.4 (via `py`). torch 2.15 + sentence-transformers 6.3 installed fine on it (2026-12-17), so no fallback needed. (If ever needed: `pip install uv` then `uv venv -p 3.12`.)
- Docker Desktop 29.10 (WSL2), installed 2026-12-17. Postgres 17.12 + pgvector 1.0.0 via `docker compose up -d db`.
- Test PDFs chosen (synthetic, in `backend/samples/`, expected facts in `backend/samples/README.md`):
  1. `01_clean_paper.pdf`: 4 pages, single column, headings
  2. `02_two_column_table.pdf`: 2 pages; p1 two-column, p2 two tables
  3. `03_scanned_contract.pdf`: 2 pages, image-only (0 extractable chars; must be detected and logged)

## Weekly log
Short status here. Full notes per week (what was built, how it works, measurements, failure cases, interview answers) are in [docs/weeks/](docs/weeks/README.md).

### Week 1: PDF -> pages -> chunks ([notes](docs/weeks/week-01-pdf-to-chunks.md))
- Status: done 2026-12-16 (extract.py, chunker.py, ingest.py CLI, 14 pytest tests). Committed on branch `week-1-pdf-to-chunks`. To do: read chunker.py.
- Measured with `--chunk-size 800 --overlap 100`: clean paper 4 pages -> 12 chunks; two-column 2 pages -> 8 chunks; scanned 0 chars -> 0 chunks + warning.
- What confused me: ___

### Week 2: FastAPI + PostgreSQL ([notes](docs/weeks/week-02-api-and-database.md))
- Status: done 2026-12-17, committed on branch `week-2-api` (upload/list/get/delete, Postgres metadata, files on disk, 12 API tests, verified in Docker). To do: read app/documents.py and app/db.py.
- Bug found and fixed: first request after a DB restart was 503 after 5 s (pool retried dead connections with backoff); now 200 in 0.25 s. Good interview story, see notes.
- What confused me: ___

### Week 3: Ingestion into the database ([notes](docs/weeks/week-03-ingestion.md))
- Status: done 2026-12-17, committed on branch `week-3-ingestion`. Upload now extracts, cleans, chunks and stores chunks (`chunks` table, ON DELETE CASCADE); `GET /documents/{id}/chunks`; scanned PDFs stored as `no_text`. To do: read upload_document + clean_text.
- Measured: ingestion on upload 89 ms (clean paper, 12 chunks), 74 ms (two-column, 8 chunks), 18 ms (scanned, 0 chunks).
- Eval set started: 19 questions in `backend/eval/questions.json`, evidence pages checked by a test.
- What confused me: ___

### Week 4: Embeddings + vector search ([notes](docs/weeks/week-04-embeddings-and-search.md))
- Status: code done 2026-12-17 on branch `week-4-embeddings`, not committed. Chunks get 384-dim MiniLM embeddings in pgvector; `POST /search`; eval script `backend/eval/evaluate_retrieval.py`. To do: read embeddings.py, app/search.py, the eval script; commit.
- Model chosen by measurement: MiniLM Recall@3 1.00 vs bge-small 0.88 (bge missed both table questions). Chunk size 800 kept: 1500 truncated 6 of 12 chunks at the 256-token limit.
- No score threshold can detect "not in document" (answerable min 0.12 < unanswerable max 0.50): handle it in the Week 5 prompt.
- Gotcha: `localhost` cost 2 s per request on Windows (IPv6 first); use 127.0.0.1. Matters for Flutter in Week 6.
- What confused me: ___

### Compressed plan (proposed 2026-12-16 to finish quickly; not yet confirmed)
| Dates | Roadmap weeks | Focus |
|---|---|---|
| Dec 16-22 | 1 (finish) + 2 + 3 | Commit Week 1. FastAPI upload/list/delete, Postgres+pgvector in Docker, store chunks on upload (reuse chunker). |
| Dec 23-29 | 4 + 5 | Embeddings + top-K search, then RAG with page citations and "not in document". Write eval questions as I go. |
| Dec 30-Jan 5 | 6 | Flutter: upload, document list, chat with citations (Bloc). |
| Jan 6-13 | 7 + 8 | 30 eval questions, Recall@K/latency, docker-compose, README, diagram, demo video. |

## Measurements (for resume later)
- Recall@K (retrieval, 16 questions, within-document, MiniLM, 800/100): @1 0.75, @3 1.00, @5 1.00; MRR 0.88 (Week 4; small easy set, optimistic)
- Precision@K: @1 0.75, @3 0.60, @5 0.48 (Week 4)
- Median latency: search 40 ms (p95 45 ms) through the API; upload 0.5-0.7 s per sample PDF, mostly embedding (Week 4). Answer latency with LLM: ___
- Number of eval questions: 19 so far (target 30-50 by Week 7)
- Number of tests: 65 (Week 4: + 2 embeddings, 10 search)

## Open issues / decisions
- Chunks stay within a page boundary (for simple citations). Trade-off: ___
- Scanned PDFs: Week 1 only detects and logs them. OCR is out of scope unless time remains after Week 8.
