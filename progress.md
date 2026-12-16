# Progress: RAG Document Intelligence Assistant

Current week: 1 code complete (2026-12-16), not yet committed. Started 2026-11-18, so about 3 weeks behind plan: see compressed plan below.

## Environment
- OS: Windows (Git Bash / MINGW64)
- Python version: 3.14.4 (via `py`). Fine for Week 1 (PyMuPDF, pytest). Risk: Week 4 `sentence-transformers`/`torch` wheels. Check then; fallback is `py -3.12 -m venv .venv`.
- Test PDFs chosen (synthetic, in `backend/samples/`, expected facts in `backend/samples/README.md`):
  1. `01_clean_paper.pdf`: 4 pages, single column, headings
  2. `02_two_column_table.pdf`: 2 pages; p1 two-column, p2 two tables
  3. `03_scanned_contract.pdf`: 2 pages, image-only (0 extractable chars; must be detected and logged)

## Weekly log
Short status here. Full notes per week (what was built, how it works, measurements, failure cases, interview answers) are in [docs/weeks/](docs/weeks/README.md).

### Week 1: PDF -> pages -> chunks ([notes](docs/weeks/week-01-pdf-to-chunks.md))
- Status: code done 2026-12-16 (extract.py, chunker.py, ingest.py CLI, 14 pytest tests passing). To do: read chunker.py, commit.
- Measured with `--chunk-size 800 --overlap 100`: clean paper 4 pages -> 12 chunks; two-column 2 pages -> 8 chunks; scanned 0 chars -> 0 chunks + warning.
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
- Number of eval questions: ___
- Number of tests: 14 (Week 1)

## Open issues / decisions
- Chunks stay within a page boundary (for simple citations). Trade-off: ___
- Scanned PDFs: Week 1 only detects and logs them. OCR is out of scope unless time remains after Week 8.
