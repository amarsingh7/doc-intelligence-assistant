# Document Intelligence Assistant

Upload PDFs, ask questions about them, and get answers that cite the page they came from, or a plain "I could not find this in the document." It's a retrieval-augmented generation (RAG) system: a Flutter app, a FastAPI backend, PostgreSQL + pgvector, local embeddings, and a local LLM through Ollama. Everything runs on a laptop, for free, with no API keys.

```
Q: How many apiaries were studied?
A: 42 rooftop apiaries were studied across three cities over 18 months [1].
   [1] 01_clean_paper.pdf, page 1: "We studied 42 rooftop apiaries across three cities over 18 months. ..."
```

**[Watch the 2-minute demo on YouTube](https://youtu.be/ZK-PtQQvd6w)**: upload a PDF, ask questions, open a cited passage, and see it decline a question the document doesn't answer.

| Documents | Answer with a citation | The cited passage |
|---|---|---|
| <img src="docs/screenshots/documents.png" width="250" alt="Document list: three PDFs, one flagged as a scan with no text"> | <img src="docs/screenshots/answer.png" width="250" alt="Chat: an answer citing page 1, a question the document doesn't answer, and a summary"> | <img src="docs/screenshots/passage.png" width="250" alt="Bottom sheet showing the page 1 passage behind citation [1]"> |

## Architecture

```mermaid
flowchart LR
    app["Flutter app<br/>(web, Android, iOS)"] -- "HTTP + JSON" --> api

    subgraph compose["docker compose"]
        api["FastAPI<br/>ingestion + retrieval + RAG<br/>MiniLM embeddings in-process"]
        db[("PostgreSQL + pgvector<br/>documents, chunks + vectors,<br/>chat history")]
        files[/"uploads volume<br/>PDF files"/]
    end

    api --> db
    api --> files
    api -- "generate(prompt)" --> ollama["Ollama on the host<br/>llama3.2:3b"]
```

- **Upload:** PDF → text per page (PyMuPDF; tables become one line per row, "Plan: Pro; Customers: 610") → clean → chunks of 800 characters with 100 overlap, never crossing a page → one 384-number embedding per chunk (`all-MiniLM-L6-v2`) → stored in one transaction with the file.
- **Question:** embed the question → 3 nearest chunks by cosine distance (pgvector) → prompt with numbered passages and their pages → LLM → answer with `[n]` citations → saved to the chat history.
- **Ingestion is separate from answering**: a PDF is parsed and embedded once, never per question.

Sequence diagrams, the data model and how deletion works: [docs/architecture.md](docs/architecture.md).

## Results

Measured on 4 fictional PDFs and 50 questions (42 answerable, 8 not answerable from the documents), on a laptop CPU (i3-1315U, 16 GB RAM, no GPU). Full method and failures: [docs/evaluation-report.md](docs/evaluation-report.md).

| What | Result |
|---|---|
| Retrieval Recall@3, within the question's document | **1.00** (42/42), MRR 0.90 |
| Answerable questions answered correctly and cited | **36/42** (33/42 before the quality fixes) |
| Unanswerable questions answered "not found" | **8/8** |
| Answers containing a fact that is not in the documents | **0** |
| Search through the API | median 20-26 ms running natively, 72 ms in Docker on Windows |
| Answer through the API | median 19-26 s across runs; most of it is the 3B model reading the prompt on a CPU |

The 6 remaining failures all had the right passage retrieved, so the small local model causes them. They are a table total, a rule that changes on a date, a question that needs two passages, a contradiction it missed, a wrong citation, and a prompt injection in a PDF that made the model refuse. Two cheap fixes after Week 8 measured +3 answers: tables are extracted as rows with their column names, and citations of the document's own section numbers (`[3.2]`) are mapped back to the passage. Details are in the report.

## Quick start (Docker)

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and [Ollama](https://ollama.com).

```bash
ollama pull llama3.2:3b             # the LLM, 2 GB, runs on your machine
docker compose up -d --build        # database + API; the first build took 7 min (downloads PyTorch)
docker compose ps                   # wait until api shows (healthy), about 20 s
```

Then open http://127.0.0.1:8000/docs to try the API in the browser, or run the app:

```bash
cd mobile
flutter pub get
flutter run -d chrome                                        # web
flutter run -d emulator-5554                                 # Android emulator
flutter run -d <phone> --dart-define=API_URL=http://<laptop Wi-Fi IP>:8000   # a phone on the same Wi-Fi
```

Useful commands:

```bash
docker compose logs -f api          # one line per request, with a request id
docker compose down                 # stop (documents are kept in volumes)
docker compose down -v              # stop and delete all documents
```

Ollama runs on the host, not in Docker: it already has the model, and it's where a GPU would be. The API reaches it at `host.docker.internal:11434`. On Linux (not tested), Ollama must listen on all interfaces: `OLLAMA_HOST=0.0.0.0 ollama serve`.

## Development without Docker

```bash
docker compose up -d db             # only the database
cd backend
python -m venv .venv
.venv\Scripts\activate              # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload       # http://127.0.0.1:8000, about 20 s to start
```

Stop the `api` container first (`docker compose stop api`): both use port 8000. Use `127.0.0.1` rather than `localhost` on Windows: `localhost` tries IPv6 first and cost 2 s per request from Python clients.

## Tests and evaluation

```bash
cd backend
pytest                                         # 287 tests; needs the database, not Ollama
python eval/evaluate_retrieval.py              # Recall@K, Precision@K, MRR (no server needed)
python eval/evaluate_answers.py                # the 50-question answer eval (needs Ollama, ~16 min)
python eval/measure_latency.py --ask 5         # timings through the running API

cd ../mobile
flutter analyze
flutter test                                   # 60 tests, no backend needed
```

## API

| Method | Path | What it does |
|---|---|---|
| `POST` | `/documents` | Upload a PDF (max 20 MB): extract, chunk, embed, store. `201` |
| `GET` | `/documents` | List documents, newest first, with chunk counts |
| `GET` | `/documents/{id}` | One document |
| `GET` | `/documents/{id}/chunks` | The stored chunks, to inspect ingestion |
| `DELETE` | `/documents/{id}` | Delete the document, its chunks, chat history and file. `204` |
| `POST` | `/search` | Nearest chunks for a question, no LLM |
| `POST` | `/ask` | Answer with citations; saved to the chat history |
| `GET` | `/documents/{id}/messages` | A document's chat history |
| `GET` | `/health` | Database reachable: `{"status": "ok"}` |

Errors are JSON: `{"detail": "..."}`. `400` not a PDF, `404` unknown document, `413` too large, `422` invalid input, `503` database or LLM unavailable, `500` anything unexpected (with a `request_id` to find it in the logs).

## Configuration

Environment variables, or a `backend/.env` file ([backend/.env.example](backend/.env.example)). Defaults are in [backend/app/config.py](backend/app/config.py).

| Variable | Default | |
|---|---|---|
| `DATABASE_URL` | `postgresql://rag:rag@localhost:5432/rag` | Docker sets `@db:5432` |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Docker sets `http://host.docker.internal:11434` |
| `LLM_MODEL` | `llama3.2:3b` | Any model in `ollama list` |
| `LLM_TIMEOUT_SECONDS` | `180` | |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `800` / `100` | Characters. Re-upload documents after changing |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Must make 384-number vectors (checked at startup). The Docker image only contains this one |
| `UPLOAD_DIR` | `data/uploads` | Docker: `/data/uploads` (a volume) |
| `MAX_UPLOAD_BYTES` | `20971520` (20 MB) | |
| `CORS_ORIGIN_REGEX` | `http://(localhost\|127\.0\.0\.1)(:\d+)?` | Web pages allowed to call the API |
| `LOG_LEVEL` | `INFO` | `DEBUG` also logs health checks |

At startup the API logs the settings in effect (without the password) and whether Ollama has the model.

## Project layout

```
backend/
  app/            FastAPI app: routes, database, settings, logging (main.py builds it)
  extract.py      PDF → text per page (PyMuPDF), tables as rows with headers
  chunker.py      text → overlapping chunks that end at sentence boundaries
  embeddings.py   text → vectors (Sentence Transformers)
  rag.py          prompt building, citation parsing and repair, "not found" detection
  llm.py          generate(prompt) -> str, backed by Ollama
  eval/           evaluation questions, scripts and results
  tests/          pytest
  Dockerfile
mobile/           Flutter + Bloc app
docs/
  architecture.md, evaluation-report.md, demo-script.md
  weeks/          build notes, one file per week
docker-compose.yml
```

## Limitations

- **No login or permissions.** Anyone who can reach port 8000 can read and delete every document. Docker publishes the port on every network interface. That's how a phone on the same Wi-Fi can use the app, but anyone else on that Wi-Fi can too. On a network you don't trust, change `"8000:8000"` to `"127.0.0.1:8000:8000"` in docker-compose.yml.
- **Slow answers on a CPU:** 19 s median with a 3B model. A GPU or a hosted LLM would change this; only `llm.py` would need a new class.
- **Scanned PDFs have no text** and are stored as `no_text` (no OCR).
- **Tables are only found if they have drawn lines**, and finding them costs about 1.2 s per uploaded page that has lines. A table without lines stays flattened into loose numbers.
- **The small model sometimes cites the document's own section numbers** (`[3.2]`). The API maps them back to the passage holding that heading, but only when exactly one passage holds it; otherwise the citation is dropped.
- **Only measured one question at a time.** Several people asking at once was not tested.

## How I'd scale it (not done)

Today it runs for one person on one laptop: the phone reaches the backend over the home Wi-Fi, and there are no users. The steps below are in order of effort; each one is useful on its own.

1. **Demo mode, so others can try it safely.** A setting that loads the sample PDFs at startup, turns off upload and delete (`403`), and limits questions per visitor per hour. No stranger's file is ever stored, so no accounts are needed.
2. **A web app.** `flutter build web` with the public `API_URL`, on a free static host (GitHub Pages, Cloudflare Pages). `CORS_ORIGIN_REGEX` must allow that address. Visitors open a link; nothing to install.
3. **A public HTTPS address for the backend.** Either Cloudflare Tunnel from the laptop (free, but live only while the laptop runs Docker and Ollama), or an always-on cloud server. The Android app is then built with the HTTPS address, and plain HTTP can be turned off in the app.
4. **A private space per install, without accounts.** The app makes a random ID on first launch and sends it with every request. Each document stores its owner's ID, and every query filters by it, so a new install starts empty. This is **not authentication**: whoever has the ID is the owner, so it needs HTTPS. Clearing the app's data loses the documents. It also needs limits per ID and automatic deletion of old documents.
5. **Real accounts** when documents must survive a reinstall or move between devices: a login, and the owner taken from the login instead of the app.
6. **More people at once.** The LLM breaks first. One CPU answers one question at a time (about 20 s), so the fifth person in line waits about 2 minutes. Search is cheap (20 ms median). `/ask` already returns its database connection before generating, so slow answers don't block uploads. Options:
   - a GPU server;
   - a hosted LLM: only [llm.py](backend/llm.py) needs a new class. The trade-offs: the question and passages leave the machine, it costs money or has free-tier limits, and the evaluation must be rerun, because its numbers are for `llama3.2:3b`;
   - a queue for questions, with the app showing the place in line.
7. **Running it properly:**
   - a real database password, and a new volume, since Postgres only reads it on first start;
   - backups of the `pgdata` and `uploads` volumes;
   - alerts on the request log;
   - Play Store or App Store releases instead of sharing the APK.

## How it was built

Over 8 weeks, following [rag-roadmap.md](rag-roadmap.md), with an AI coding assistant. Each week's notes cover what was built, the design decisions, real measurements, failure cases and interview questions: [docs/weeks/](docs/weeks/README.md). Status: [progress.md](progress.md).
