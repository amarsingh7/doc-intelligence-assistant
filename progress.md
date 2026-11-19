# Progress: RAG Document Intelligence Assistant

Current week: 0 (not started, environment checked, test PDFs ready)

## Environment
- OS: Windows (Git Bash / MINGW64)
- Python version: 3.14.4 (via `py`). Fine for Week 1 (PyMuPDF, pytest). Risk: Week 4 `sentence-transformers`/`torch` wheels. Check then; fallback is `py -3.12 -m venv .venv`.
- Test PDFs chosen (synthetic, in `backend/samples/`, expected facts in `backend/samples/README.md`):
  1. `01_clean_paper.pdf`: 4 pages, single column, headings
  2. `02_two_column_table.pdf`: 2 pages; p1 two-column, p2 two tables
  3. `03_scanned_contract.pdf`: 2 pages, image-only (0 extractable chars; must be detected and logged)

## Weekly log
(Add one entry per week: what works, what I measured, what confused me, repo link.)

### Week 1
- Status: not started

## Measurements (for resume later)
- Recall@K: ___
- Precision@K: ___
- Median latency: ___
- Number of eval questions: ___
- Number of tests: ___

## Open issues / decisions
- Chunks stay within a page boundary (for simple citations). Trade-off: ___
- Scanned PDFs: Week 1 only detects and logs them. OCR is out of scope unless time remains after Week 8.
