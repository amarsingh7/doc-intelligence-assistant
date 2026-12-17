# Progress: RAG Document Intelligence Assistant

Current week: 3 code complete (2026-12-17), not committed; Week 4 next. Weeks 1-2 done and committed. Started 2026-11-18, so about 3 weeks behind plan: see compressed plan below.

## Environment
- OS: Windows (Git Bash / MINGW64)
- Python version: 3.14.4 (via `py`). Fine for Weeks 1-2. Risk: Week 4 `sentence-transformers`/`torch` wheels. Check then. Python 3.12 is not installed; fallback is `pip install uv` then `uv venv -p 3.12` (tested 2026-12-16: uv downloads 3.12 by itself).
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
- Status: code done 2026-12-17 on branch `week-3-ingestion`, not committed. Upload now extracts, cleans, chunks and stores chunks (`chunks` table, ON DELETE CASCADE); `GET /documents/{id}/chunks`; scanned PDFs stored as `no_text`. To do: read upload_document + clean_text, commit.
- Measured: ingestion on upload 89 ms (clean paper, 12 chunks), 74 ms (two-column, 8 chunks), 18 ms (scanned, 0 chunks).
- Eval set started: 19 questions in `backend/eval/questions.json`, evidence pages checked by a test.
- What confused me: ___

### Compressed plan (proposed 2026-12-16 to finish quickly; not yet confirmed)
| Dates | Roadmap weeks | Focus |
|---|---|---|
| Dec 16-22 | 1 (finish) + 2 + 3 | Commit Week 1. FastAPI upload/list/delete, Postgres+pgvector in Docker, store chunks on upload (reuse chunker). |
| Dec 23-29 | 4 + 5 | Embeddings + top-K search, then RAG with page citations and "not in document". Write eval questions as I go. |
| Dec 30-Jan 5 | 6 | Flutter: upload, document list, chat with citations (Bloc). |
| Jan 6-13 | 7 + 8 | 30 eval questions, Recall@K/latency, docker-compose, README, diagram, demo video. |

## Measurements (for resume later)
- Recall@K: ___
- Precision@K: ___
- Median latency: ___
- Number of eval questions: 19 so far (target 30-50 by Week 7)
- Number of tests: 53 (Week 3: 14 Week 1 + 4 cleaning, 15 API, 20 eval-set checks)

## Open issues / decisions
- Chunks stay within a page boundary (for simple citations). Trade-off: ___
- Scanned PDFs: Week 1 only detects and logs them. OCR is out of scope unless time remains after Week 8.
