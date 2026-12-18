# Progress: RAG Document Intelligence Assistant

Current week: 8 complete (2026-12-17). All 8 roadmap weeks are built, committed and merged into `master`. Quality fixes from the Week 7 evaluation done, committed on `master`. Started 2026-11-18 (about 3 weeks behind the original plan), but finished well ahead of the compressed plan below, which ended on Jan 13. Demo video recorded 2026-12-18 and linked in the README, with screenshots. The roadmap is complete.

## Environment
- OS: Windows (Git Bash / MINGW64)
- Python version: 3.14.4 (via `py`). torch 2.15 + sentence-transformers 6.3 installed fine on it (2026-12-17), so no fallback needed. (If ever needed: `pip install uv` then `uv venv -p 3.12`.)
- Docker Desktop 29.10 (WSL2), installed 2026-12-17. Postgres 17.12 + pgvector 1.0.0 via `docker compose up -d db`. Since Week 8 the API runs in Docker too: `docker compose up -d --build`.
- Phone for testing: Xiaomi M2004J19PI, Android 11, connected to adb over Wi-Fi. Laptop's Wi-Fi IP was 192.168.1.8 (it can change).
- LLM: Ollama 0.40.23 (installed 2026-12-17 with winget), model `llama3.2:3b` (2.0 GB). Free and local, my choice for a personal project. Laptop: i3-1315U, 16 GB RAM, no NVIDIA GPU, so it runs on the CPU.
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
- Status: done 2026-12-17, committed on branch `week-4-embeddings`. Chunks get 384-dim MiniLM embeddings in pgvector; `POST /search`; eval script `backend/eval/evaluate_retrieval.py`. To do: read embeddings.py, app/search.py, the eval script.
- Model chosen by measurement: MiniLM Recall@3 1.00 vs bge-small 0.88 (bge missed both table questions). Chunk size 800 kept: 1500 truncated 6 of 12 chunks at the 256-token limit.
- No score threshold can detect "not in document" (answerable min 0.12 < unanswerable max 0.50): handle it in the Week 5 prompt.
- Gotcha: `localhost` cost 2 s per request on Windows (IPv6 first); use 127.0.0.1. Matters for Flutter in Week 6.
- What confused me: ___

### Week 5: RAG answers with citations ([notes](docs/weeks/week-05-rag-answers.md))
- Status: done 2026-12-17, committed on branch `week-5-rag`. `POST /ask`: top 3 chunks -> prompt with numbered passages + pages -> local LLM (Ollama, llama3.2:3b) -> answer + citations, or the fixed "I could not find this in the document." LLM behind `generate(prompt) -> str` (`backend/llm.py`). Answer eval: `backend/eval/evaluate_answers.py`. To do: read llm.py, rag.py, app/ask.py, the eval script.
- Measured (19 questions, Ollama restarted before each run): 13/16 answerable correct and cited, 3/3 unanswerable said not found, no retrieval misses. 3 passages: median 22.1 s per answer vs 32.5 s with 5, same accuracy, so the default is 3.
- Failures, all from the 3B model: table total (q15, said not found), the contradiction (q19, near-duplicate passages outvoted the table), 1 wrong citation.
- Measuring mistake: Ollama's prompt cache made re-runs look 2x faster and once changed 3 answers. Restart Ollama before timing runs.
- What confused me: ___

### Week 6: Flutter app ([notes](docs/weeks/week-06-flutter-app.md))
- Status: done 2026-12-17, committed on branch `week-6-flutter`. Flutter + Bloc app in `mobile/`: upload, document list, chat with citation chips that open the passage. Backend: chat history (`messages` table, `GET /documents/{id}/messages`) and CORS for the web app. To do: read api_client.dart, the two blocs, chat_page.dart; run on the Android emulator.
- Checked for real: the app's API client against the real backend + Ollama (answer 20.9 s, not found 17.1 s, history, delete); the web build in Chrome loads documents (CORS works). Android not run yet.
- Bugs found re-reading the blocs: Retry during a pending answer lost the question; refresh during upload listed a document twice. Both fixed and tested.
- What confused me: ___

### Week 7: Evaluation and reliability ([notes](docs/weeks/week-07-evaluation.md), [report](docs/evaluation-report.md))
- Status: done 2026-12-17, committed on branch `week-7-evaluation`. 50 questions (was 19) with types, a new generated 4-page handbook PDF, number-based faithfulness check, latency script for the API, 2 upload-failure tests and a retrieval regression test. To do: read answer_checks.py and _judge; re-check the manual faithfulness review.
- Measured: Recall@3 0.98 (document) / 0.93 (all documents); 33/42 answerable correct and cited; 8/8 unanswerable said not found; 0 answers with facts not in the documents; /search p50 20 ms, p95 27 ms; /ask p50 19 s.
- Found: the model cites the handbook's section numbers ([3.2]) instead of passage numbers; a prompt injection made it refuse (A/B test); a grader bug from chunk overlap (q33).
- What confused me: ___

### Week 8: Polish and deployment ([notes](docs/weeks/week-08-polish-and-deployment.md))
- Status: done 2026-12-17, committed on branch `week-8-polish`, merged into `master`.
- Built:
  - API Dockerfile: CPU-only PyTorch, model inside the image, non-root, healthcheck; `api` service in docker-compose.yml.
  - Request logging with request ids and a JSON 500 (`app/logs.py`).
  - `LOG_LEVEL`, settings logged at startup, Ollama check at startup.
  - Root README, docs/architecture.md (Mermaid diagrams), docs/demo-script.md.
- To do: read Dockerfile, docker-compose.yml, app/logs.py.
- Demo video: recorded 2026-12-18, [on YouTube](https://youtu.be/ZK-PtQQvd6w).
- Measured:
  - image: 2.67 GB (PyTorch 817 MB), first build 431 s, start to ready ~9 s;
  - in Docker: /search p50 72 ms (native 20-26 ms), upload 0.3-0.7 s, Recall@3 41/42, /ask 26 s (Ollama-bound).
- Debugged the slower search in Docker: not the network (~5 ms) and not the DB; it's CPU time around embedding. Tried PyTorch thread settings, no clear win, kept the defaults.
- Checked in Docker:
  - uploads survive a new container;
  - delete leaves 0 rows and no file;
  - with Ollama down, upload/search work and /ask returns 503;
  - Flutter live test passes;
  - the phone reaches the API over Wi-Fi.
- Android: the APK builds (first build 419 s) and runs on my phone over Wi-Fi against the Docker backend. First install refused by MIUI until "Install via USB" was on. Uploaded one of my own PDFs from the phone and asked 3 questions: all cited, to the point, 11-26 s each.
- What confused me: ___

### After Week 8: Quality fixes ([notes](docs/weeks/quality-fixes.md), [report section 9](docs/evaluation-report.md#9-after-the-quality-fixes))
- Status: done 2026-12-17, committed on `master`.
- Built:
  - tables extracted as rows with column names (`extract.py`, PyMuPDF `find_tables`);
  - citations of section numbers (`[3.2]`) mapped back to the passage holding that heading (`rag.py`).
- To do: read `_page_text`, `_table_rows` and `resolve_section_citations`.
- Measured, 4 full answer runs, model unloaded before each:
  - 33 -> **36/42** answerable, no losses; tables 2/5 -> 4/5;
  - Recall@3 within the document 42/42, MRR 0.90;
  - table finder costs ~1.2 s per page with drawn lines.
- Tried and removed:
  - a prompt rule against section numbers: the model kept citing `[3.2]`;
  - a near-duplicate filter: q19's contradicting passage was already in the top 3, so the Week 7 diagnosis was wrong.
- Learned: a rerun with the model unloaded gives identical answers, but one added prompt sentence flipped 2 unrelated answers. Only count gains the change explains.

### After Week 8: App UI polish ([mobile/README.md](mobile/README.md#look-and-feel))
- Status: done 2026-12-17, committed on `master`.
- Built:
  - one theme (`lib/theme.dart`), light and dark;
  - redesigned documents and chat screens: app bar with the app's name, "Documents" heading with a count, upload card with progress, chat bubbles, highlighted `[1]` markers, source chips, copy button, "reading" dots with a seconds counter;
  - the file size is checked before uploading (20 MB);
  - no DEBUG banner.
- Fixed on the phone: the details sheet's last row was hidden under MIUI's black navigation bar. The app draws behind that bar, and the sheet didn't leave room for it. Both sheets now add the bar's height.
- Checked: 60 Flutter tests (+13), including large system text on a small screen, dark theme, copy, the seconds counter, a 25-document list that scrolls clear of the upload button, and the sheet above a 48-pixel navigation bar (this test fails without the fix). Screens were rendered to PNG in light and dark mode and reviewed. Release build installed on the phone.
- To do: read `chat_entry_view.dart` (keys, AnimatedSwitcher, AnimatedSize); record the demo with a release build.

### Compressed plan (proposed 2026-12-16; finished early, all 8 weeks done by Dec 17)
| Dates | Roadmap weeks | Focus |
|---|---|---|
| Dec 16-22 | 1 (finish) + 2 + 3 | Commit Week 1. FastAPI upload/list/delete, Postgres+pgvector in Docker, store chunks on upload (reuse chunker). |
| Dec 23-29 | 4 + 5 | Embeddings + top-K search, then RAG with page citations and "not in document". Write eval questions as I go. |
| Dec 30-Jan 5 | 6 | Flutter: upload, document list, chat with citations (Bloc). |
| Jan 6-13 | 7 + 8 | 30 eval questions, Recall@K/latency, docker-compose, README, diagram, demo video. |

## Measurements (for resume later)
- Recall@K (retrieval, 16 questions, within-document, MiniLM, 800/100): @1 0.75, @3 1.00, @5 1.00; MRR 0.88 (Week 4; small easy set, optimistic)
- Precision@K: @1 0.75, @3 0.60, @5 0.48 (Week 4)
- Median latency: search 40 ms (p95 45 ms) through the API; upload 0.5-0.7 s per sample PDF, mostly embedding (Week 4). Answer with local LLM on a laptop CPU: median 22.1 s (max 30.6 s) with 3 passages; ~60-80% of it is the model reading the prompt (Week 5)
- Answer quality (Week 5, llama3.2:3b, 3 passages): 13/16 answerable correct and cited; 3/3 unanswerable said "not found"; 21/24 citations pointed at a passage holding the evidence
- Number of eval questions: 50 (42 answerable, 8 unanswerable) on 3 text PDFs + 1 scanned (Week 7)
- Week 7 (50 questions, llama3.2:3b, top 3): Recall@3 0.98 within a document, 0.93 across all; 33/42 answerable correct and cited; 8/8 unanswerable said not found; 31/36 answers fully supported by their citations on manual review, 0 with facts not in the documents; /search p50 20 ms, p95 27 ms; /ask p50 19 s on a laptop CPU
- Week 8 (Docker on Windows, same laptop): API image 2.67 GB, container start to ready ~9 s; /search p50 72 ms, p95 111 ms in Docker vs 26 ms / 43 ms native the same day; Recall@3 through the container 41/42
- After Week 8, quality fixes (same 50 questions, llama3.2:3b, top 3): 36/42 answerable correct and cited (was 33), tables 4/5 (was 2/5), 8/8 unanswerable said not found, number check 36/37; Recall@3 1.00 (42/42) within a document, 0.95 across all, MRR 0.90; upload extraction +1.2 s per page with a ruled table
- Number of tests: backend 287 (quality fixes: + 13; Week 8: + 20 logging/Ollama-check tests; Week 7: + 119 eval-set checks, + 3 failure/regression tests; Week 6: + 8; Week 5: + 59), Flutter app 60 + 1 live test (UI polish: + 13). None need Ollama except the live test.

## Open issues / decisions
- Chunks stay within a page boundary (for simple citations). Trade-off: ___
- Scanned PDFs: Week 1 only detects and logs them. OCR is out of scope unless time remains after Week 8.
