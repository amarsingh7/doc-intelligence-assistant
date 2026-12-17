# Week 8: Polish and deployment

**Status:** done 2026-12-17 on branch `week-8-polish`, not committed yet. Backend 274 tests passing; the whole backend runs with `docker compose up -d --build`.
**Who wrote what:** written with Claude on Dec 17: the Dockerfile, the `api` service in docker-compose.yml, `app/logs.py`, the settings and Ollama startup check, the README, architecture.md and the demo script. The Docker measurements and the phone run were done together.
- [ ] I have read `backend/Dockerfile`, `docker-compose.yml` and `app/logs.py`, and can explain every line.
- [ ] I have recorded the demo video ([docs/demo-script.md](../demo-script.md)) and linked it in the README.

**The deliverables:**
- [README.md](../../README.md): what it is, measured results, quick start, API, configuration, limitations.
- [docs/architecture.md](../architecture.md): component, upload, question and data-model diagrams, and how deletion works.
- [docs/demo-script.md](../demo-script.md): a 3-minute shot list for the video.

## 1. Goal
Roadmap deliverable: a deployable, documented project. Concretely:
- one command starts the database **and** the API;
- logs that let you follow one request;
- settings from the environment, checked at startup;
- clear errors;
- deleting a document cleans up everything;
- a README, an architecture diagram, and a demo video.

```
docker compose up -d --build
   ├── db   (pgvector/pgvector:pg17)  ── volume pgdata
   └── api  (built from backend/Dockerfile, waits until db is healthy)  ── volume uploads
          └── calls Ollama on the host: http://host.docker.internal:11434
phone / browser ──> http://<laptop>:8000
```

## Concepts from zero

| Term | Meaning | Here |
|---|---|---|
| **Dockerfile** | A recipe for an image: start from a base image, run commands, copy files, set the start command | [backend/Dockerfile](../../backend/Dockerfile) |
| **Image vs container** | Image = a frozen filesystem plus a start command. Container = a running copy of it, with its own writable layer that is lost when the container is removed | `docker compose up --force-recreate api` gives a new container from the same image |
| **Layer and build cache** | Each instruction makes a layer. If an instruction and its inputs haven't changed, Docker reuses the layer instead of running it again | Dependencies are installed before the code is copied, so editing a `.py` file doesn't reinstall PyTorch |
| **Build context, `.dockerignore`** | The folder sent to Docker for `COPY`. `.dockerignore` leaves files out | Tests, eval, samples, `.venv`, `data/` and `.env` stay out of the image |
| **Slim base image** | Debian with Python and little else | `python:3.14-slim`, the same Python version as my venv |
| **Named volume** | Storage managed by Docker that outlives containers | `pgdata` (database), `uploads` (PDFs) |
| **Service name as address** | Containers in one compose project share a network where each service's name resolves to its container | `DATABASE_URL=...@db:5432/rag` |
| **`host.docker.internal`** | The address of the machine running Docker, seen from inside a container | How the API reaches Ollama |
| **Healthcheck / `depends_on: service_healthy`** | Docker runs a check command repeatedly; another service can wait for "healthy", not just "started" | The API waits for `pg_isready`; Docker checks the API's `/health` |
| **Non-root user** | The process runs as an ordinary user inside the container, so a compromised app can't change the image's files | `USER app` (uid 1000) |
| **Middleware** | Code that wraps every request: runs before the route and after it | The request log in [app/logs.py](../../backend/app/logs.py#L57) |
| **Request id** | A short id per request, put in every log line and in the response | `X-Request-ID: 3f9c1a2b` |
| **ContextVar** | A variable with one value per request, even when requests run at the same time | [`request_id`](../../backend/app/logs.py#L27) |
| **Log level** | How important a line is: DEBUG < INFO < WARNING < ERROR. The setting hides everything below it | `LOG_LEVEL=DEBUG` also shows health checks |
| **12-factor config** | Settings come from environment variables, not code, so the same image runs anywhere | `Settings` in [app/config.py](../../backend/app/config.py#L13) |

## 2. What's in the repo

| File | Change |
|---|---|
| [backend/Dockerfile](../../backend/Dockerfile) | **New.** The steps, in order: CPU-only PyTorch → requirements → embedding model downloaded at build time → code. Runs as a non-root user, with a healthcheck; uvicorn runs without its own access log. |
| [backend/.dockerignore](../../backend/.dockerignore) | **New.** Only app code goes into the image |
| [docker-compose.yml](../../docker-compose.yml) | New `api` service: built from `backend/`, waits for a healthy `db`, environment for Docker, `uploads` volume, port 8000, `restart: unless-stopped` |
| [backend/app/logs.py](../../backend/app/logs.py) | **New.** [`configure_logging`](../../backend/app/logs.py#L44) (format with time, level, request id), [`add_request_logging`](../../backend/app/logs.py#L57) (one line per request, JSON 500 for unhandled errors, `X-Request-ID` header) |
| [backend/app/main.py](../../backend/app/main.py) | Logging set up from settings ([L28](../../backend/app/main.py#L28)); logs the settings at startup; Ollama check at startup ([L54](../../backend/app/main.py#L54)); middleware order ([L66](../../backend/app/main.py#L66)); the request id is readable by browser code (CORS `expose_headers`) |
| [backend/app/config.py](../../backend/app/config.py) | `log_level` (case-insensitive, validated); [`describe()`](../../backend/app/config.py#L49), the settings in one line without the password |
| [backend/llm.py](../../backend/llm.py) | [`OllamaLLM.check()`](../../backend/llm.py#L83): is Ollama reachable, and does it have the model? |
| [backend/embeddings.py](../../backend/embeddings.py) | Loads from disk only when `HF_HUB_OFFLINE` is set, which removes a false warning in Docker |
| [backend/.env.example](../../backend/.env.example) | `LOG_LEVEL` |
| [backend/tests/test_logs.py](../../backend/tests/test_logs.py) | **New.** 13 tests: request ids, request log lines, JSON 500, CORS on a 500, settings |
| [backend/tests/test_llm.py](../../backend/tests/test_llm.py) | 7 tests for `check()` |
| [backend/tests/test_api.py](../../backend/tests/test_api.py#L83) | The two upload-failure tests now check the 500 response instead of a raised exception |
| [README.md](../../README.md), [docs/architecture.md](../architecture.md), [docs/demo-script.md](../demo-script.md) | **New.** |

Document deletion with cleanup, a roadmap item for this week, was already done in Weeks 3 and 6 (`ON DELETE CASCADE` for chunks and messages, file removed after the commit) and is tested. This week it was checked in Docker: after a delete, the file is gone from the volume and the database has 0 documents, 0 chunks and 0 messages.

## 3. How it works

### `docker compose up -d --build`, in order
1. Build the `api` image. The cache is reused up to the first changed step.
2. Start `db`; wait until `pg_isready` passes.
3. Start `api`. Startup in the container, from its log:
   ```
   app.main: Starting with database db:5432/rag, uploads /data/uploads, chunks 800/100, embeddings sentence-transformers/all-MiniLM-L6-v2, LLM llama3.2:3b at http://host.docker.internal:11434, log level INFO
   embeddings: Loaded embedding model ... (384 dimensions) in 0.3 s
   app.main: Ollama is reachable and has llama3.2:3b
   Application startup complete.
   ```
4. Docker runs the healthcheck (`GET /health`); `docker compose ps` shows `(healthy)`.

### One request, through the middleware
```
request ─> CORS middleware ─> log_request: pick id, set ContextVar, start timer
                                  └─> routes (sync routes run in a worker thread; the ContextVar is copied there)
                                       log lines get [id] automatically (log record factory)
                              <─ response, or an exception ─> logged with traceback, turned into JSON 500
           CORS headers added <─ log line "POST /ask 200 20034 ms", X-Request-ID header
```
A real `/ask` in the Docker log: three lines, one id, so `grep c3aff42d` gives the whole story:
```
[c3aff42d] llm: LLM llama3.2:3b: load 0.0 s, read 653 prompt tokens in 14.4 s, wrote 44 tokens in 5.5 s
[c3aff42d] app.ask: Ask: retrieve 35 ms, generate 20.0 s, cited [3], answer 'Vegetable yield increased by 23 percent ...'
[c3aff42d] app.requests: POST /ask 200 20034 ms
```

### Why the middleware order matters
FastAPI runs the middleware added **last** first. CORS is added after the request log, so it wraps it. If it were the other way round, a 500 made by the request log would leave without CORS headers. The browser would then hide it and the web app would only see a "CORS error". A test sends a request from an allowed origin that crashes and checks the CORS header. With the order swapped, that test fails (checked).

## 4. Design decisions

| Decision | Why | Cost |
|---|---|---|
| Ollama on the host, not in compose | It already has the 2 GB model; a GPU (if any) is on the host; on Docker Desktop a container gets no GPU anyway | Not one-command on a fresh machine: install Ollama and pull the model first. On Linux it must listen on `0.0.0.0` (untested) |
| Embedding model downloaded at build time, `HF_HUB_OFFLINE=1` | The container starts without internet and without a 90 MB download; same model every start | +88 MB image; changing `EMBEDDING_MODEL` needs a rebuild |
| PyTorch from the CPU-only index | The default Linux wheel also installs NVIDIA CUDA libraries, useless without a GPU | Must keep the torch version in the Dockerfile in step with requirements.txt |
| Dependencies before code in the Dockerfile | A code change rebuilds only the last layers | None |
| One `requirements.txt` for image and tests | Simple; pytest is a few MB | pytest is in the image |
| Non-root user | Limits what a compromised app can do inside the container | The upload folder needs the right owner (set in the image; a new volume copies it) |
| One uvicorn worker | Each worker would load its own embedding model; answers wait on Ollama anyway | One process handles all requests (sync routes use a thread pool) |
| Plain-text logs, not JSON | Readable in a terminal by one person | A log system (Loki, CloudWatch) would want JSON |
| Request id: 8 hex chars, or the caller's if it's safe | Short enough to read and grep; a proxy's id is kept so logs line up | Unsafe ids are replaced. Otherwise newlines could forge log lines |
| Unhandled error → JSON 500 with the id; traceback only in the log | The client learns nothing internal but can report the id | One extra middleware on every request (a few ms, measured below) |
| `/health` checks only the database | Upload and search work without Ollama; the container shouldn't be "unhealthy" because of it | Ollama problems show at startup (warning) and in `/ask` (503), not in `/health` |
| Ollama check at startup only warns | The API is still useful without it | A problem that starts later is only seen on the next `/ask` |
| Port published on every interface | A phone on the same Wi-Fi can use the app | Anyone else on that Wi-Fi can too: there's no login. Documented, with the one-line fix |
| Kept the default PyTorch thread settings | Measured an alternative (below): no clear win, uploads got slower | Search in Docker stays at ~70 ms |

## 5. What was measured

All on the same laptop on 2026-12-17, Docker Desktop 29.10 (WSL2). Timings vary between sessions, so compare only within this table.

**Build and image**
- First build: **431 s**. 277 s of that installed the dependencies, including downloading the 209.5 MB CPU-only PyTorch wheel; 46 s downloaded the embedding model.
- Image: **2.67 GB**, of which PyTorch is 817 MB, transformers 135 MB, PyMuPDF 116 MB, SciPy 110 MB and the model 88 MB. No NVIDIA packages. The app runs as uid 1000.
- Rebuild after changing `embeddings.py`, up to healthy: 65 s. It reruns the model download, because `embeddings.py` is copied before that step.
- Container start to "startup complete": **about 9 s**. Model load is 0.3-0.5 s; the rest is importing PyTorch and friends.

**Docker vs running natively**

| | Docker | Native, today | Native, Week 7 (no middleware) |
|---|---|---|---|
| Upload: paper / report / scanned / handbook | 587 / 300 / 11 / 660 ms | 684 / 328 / 16 / 549 ms | 402 / 300 / 9 / 508 ms |
| `/search` median, p95 (250 calls) | **71.8 ms**, 110.9 ms | 25.9 ms, 43.2 ms | 20.4 ms, 27.3 ms |
| Recall@3 through the API | 41/42 | 41/42 | 41/42 |
| `/ask` median of 5 (first one cold) | 26.3 s | not measured | 19.0 s |

**Why search is ~3x slower in Docker**, found step by step:
1. **Not the network.** The server's own time per `/search` (median 67 ms) is only ~5 ms less than the client's (71.8 ms).
2. **Not the database or the HTTP plumbing.** Requests that don't embed are as fast in Docker: `GET /documents` 8.9 ms vs 11.8 ms native, `/health` 9.6 vs 9.0 ms. The pgvector query is 1-2 ms in both.
3. **The extra time is CPU work around embedding.** The logged embedding step is 19-28 ms. Yet about 40 ms more is spent in the same request outside the timed steps, and only in Docker.
4. **Experiment.** PyTorch's worker threads on Linux keep spinning on the CPUs after each computation. I tried `OMP_WAIT_POLICY=PASSIVE` (threads sleep at once) and `OMP_NUM_THREADS=1`:

   | Setting | Server total, median | Embed, median |
   |---|---|---|
   | Default | 68 ms | 28 ms |
   | `OMP_NUM_THREADS=1` | 67 ms | 30 ms |
   | `OMP_WAIT_POLICY=PASSIVE` | 45 ms | 38 ms |

   But a full latency run with PASSIVE gave a 66 ms search median, and uploads became about 2x slower (1066 ms vs 587 ms for the paper).
5. **Decision:** keep the defaults. The cause is only partly explained (spinning threads in the Linux VM). The effect is about 50 ms on an answer that takes 20 s.

**`/ask` in Docker.** The time is Ollama's, not Docker's:
- reading the prompt took 13.7-27.3 s for prompts of 503-668 tokens;
- retrieval took 14-104 ms, plus one 916 ms outlier;
- the first answer included 9.0 s of model loading.

**The middleware's cost.** It's a few milliseconds at most: natively, `/search` went from 20.4 to 25.9 ms, but that run was on a different day with a different laptop state.

**Checked in Docker**

| Check | Result |
|---|---|
| Uploads survive a new container | Uploaded, `--force-recreate api`: still listed (`200`) and the file is still in the volume, owned by `app` |
| Delete | `204`; the file is gone from the volume; database: 0 documents, 0 chunks, 0 messages |
| Ollama unreachable (test container with a wrong `OLLAMA_URL`) | Startup warning; upload and search `200`; `/ask` `503` "Cannot reach Ollama…" in 241 ms, with the same request id in the header and the error log line |
| Flutter's live contract test against the container | Passed: answer 43.2 s (including model reload), not found 26.1 s, history, delete |
| Phone on Wi-Fi (Xiaomi M2004J19PI, Android 11) reaching the container | `GET /health` from the phone (`adb shell` + `nc`): `200`, although Windows calls the Wi-Fi network "Public" (Docker Desktop's firewall rule lets it through) |
| The app on the phone | Debug APK: 419 s first build, 59 s after changing `API_URL`. The first install was refused (`INSTALL_FAILED_USER_RESTRICTED`): Xiaomi phones need "Install via USB" on. Installed on the second try (20 s). It starts and loads the document list from the container (`GET /documents 200 37 ms` in the API log). adb can't tap the screen on this phone ("USB debugging (Security settings)" is off), so I did the upload and chat by hand |
| **My own PDF, from the phone** (not one of the samples, not in the eval set) | Uploads from the phone: 4 pages / 12 chunks in 1.1 s, 3 pages / 6 chunks in 0.3 s. Three questions about my PDF: 25.6 s (7.3 s of it loading the model), 18.4 s, 11.5 s; retrieval 22-422 ms. All three answers cited pages, and they read as correct and to the point to me. The first time the system met a document I didn't write the questions for |

## 6. Failure cases

| Case | Handled? |
|---|---|
| Ollama not running or wrong `OLLAMA_URL` | **Yes:** a warning at startup; `/ask` answers 503 with the reason; everything else works (tested in Docker) |
| `OLLAMA_URL` points at something that isn't Ollama | **Yes:** the startup warning says so (tested) |
| Database not ready when the API starts | **Yes:** `depends_on: service_healthy`. If it goes down later: 503 and fast recovery (Week 2) |
| An error no route handles | **Yes:** JSON 500 with a request id; the traceback is in the log (tested) |
| That 500 reaching a browser | **Yes:** it carries CORS headers (tested; the test fails with the wrong order) |
| A forged `X-Request-ID` with spaces, symbols or 65+ characters | **Yes:** replaced by a new id (tested) |
| Container removed or rebuilt | **Yes:** documents and files are in volumes (tested). `docker compose down -v` deletes them, on purpose |
| Port 8000 already used (uvicorn running) | **No:** the `api` container fails to start. Documented in the README |
| Anyone on the same Wi-Fi | **No:** no login. Documented, with how to bind to 127.0.0.1 |
| `EMBEDDING_MODEL` changed in Docker | **No:** the container is offline, so the model can't download. Documented: rebuild |
| Linux host | Partly: `extra_hosts` added; Ollama must listen on `0.0.0.0`. Untested |
| The PDF file can't be removed after a delete | Partly: the row is gone, an orphan file is left on disk (Week 2 decision) |
| "Could not reach the Hub" warning at every start | **Fixed:** the model loads from disk in offline mode |

## 7. Tests
274 backend tests (+20 this week).

| Test | Proves |
|---|---|
| `test_every_response_has_a_request_id` | Every response has an 8-character id, different each time |
| `test_a_safe_request_id_from_the_caller_is_kept` / `test_an_unsafe_request_id_is_replaced` (4 cases) | A proxy's id is kept; spaces, `;`, 65 characters or empty get a new one |
| `test_each_request_is_logged_with_status_and_duration` | One log line `GET /documents/not-a-uuid 422 N ms`, tagged with the response's id |
| `test_route_log_lines_carry_the_same_request_id` | The upload route's "Ingested" line, written in a worker thread, has the same id as the response |
| `test_health_checks_are_logged_only_at_debug` | Docker's health checks don't fill the log at INFO |
| `test_unhandled_error_is_a_json_500_with_the_request_id` | Body is only `detail` + `request_id`; the error and traceback are logged with that id |
| `test_a_500_still_has_cors_headers` | The middleware order is right (fails if swapped) |
| `test_log_level_setting`, `test_settings_summary_leaves_out_the_password` | `debug` is accepted, `LOUD` rejected; the startup summary never shows the password |
| `test_check_*` (7) | Ollama check: model present, `llama3.2` = `llama3.2:latest`, model missing, not Ollama (HTML, wrong JSON, 500), not running |
| `test_embedding_failure_stores_nothing`, `test_disk_failure_rolls_back_the_rows` | Now check what a real client gets: a 500 |

## 8. How to run it
```
ollama pull llama3.2:3b
docker compose up -d --build                  # first build ~7 min
docker compose ps                             # api (healthy)
docker compose logs -f api                    # request log
docker compose logs api | grep <request id>   # one request
docker compose exec db psql -U rag -d rag     # look at the data
docker compose down                           # stop; data kept
cd backend; python eval/measure_latency.py --ask 5   # works against the container too
```
The phone: [README](../../README.md#quick-start-docker) and [mobile/README.md](../../mobile/README.md).

## 9. Interview questions

**How did you deploy it?**
With Docker Compose: one container for PostgreSQL with pgvector, one for the FastAPI app, and named volumes for the database and uploaded PDFs. The API image installs CPU-only PyTorch and has the embedding model inside, so it starts in about 9 seconds without internet. It runs as a non-root user and has a healthcheck, and compose starts it only once the database is healthy. The LLM runs in Ollama on the host, which the container reaches at `host.docker.internal`. It isn't deployed on the internet: it has no login, and I've listed what that would need.

**How do you handle document deletion?** (a roadmap question)
One `DELETE` on the documents table, in a transaction. Foreign keys with `ON DELETE CASCADE` delete the document's chunks, their embeddings and its chat history in the same statement. After the commit I delete the PDF file. If that fails, I'm left with an unused file, never with a row pointing at a missing file. The vectors' HNSW index entries are cleaned up later by autovacuum; deleted rows can't be returned before then. If someone deletes a document while its answer is being generated, saving the answer hits the foreign key and returns 404. I checked it in Docker too: after a delete there are 0 rows in every table and no file in the volume.

**How do you do logging?**
One line per request with method, path, status and duration, and every line written during that request carries the same 8-character request id. The id is in a ContextVar, which FastAPI copies into the worker thread that runs the route. A log record factory attaches it to every line, from any module. The id is returned in the `X-Request-ID` header and in 500 errors, so "it failed" plus an id finds the traceback with one grep. Health checks are logged only at DEBUG, so Docker's checks every 30 seconds don't bury real requests.

**How do you handle errors?**
In layers:
- bad input: 422 from Pydantic validation;
- known problems: a clear 4xx (not a PDF 400, too large 413, unknown document 404);
- dependencies down: 503 with the reason (database or Ollama);
- anything else: a JSON 500 with a request id, the traceback only in the log.

A detail I tested: the 500 must still carry CORS headers. Otherwise the browser hides it and the web app shows a misleading "CORS error". In FastAPI the middleware added last runs first, so the CORS middleware has to be added after the logging one.

**How do you manage configuration?**
Every setting is an environment variable read by a pydantic-settings class, with defaults for local development. Values are validated at startup: bad chunk sizes, an unknown log level, or an embedding size that doesn't match the database column stop the app with a clear message instead of failing on the first request. At startup it logs the settings in effect without the password, which in Docker answers "which database and which LLM is this using?". Docker Compose sets the container's values, and a `.env` file is for local overrides.

**Tell me about something that behaved differently in Docker.**
Search was about 3.5 times slower in the container: 72 ms median vs 20-26 ms natively. I measured where the time went instead of guessing:
- the network hop was only ~5 ms;
- requests that don't embed anything were as fast as natively;
- the database query was 1-2 ms in both;
- so the extra ~40 ms was CPU time around embedding.

PyTorch's threads keep spinning after each computation on Linux. Making them sleep (`OMP_WAIT_POLICY=PASSIVE`) cut the server time from 68 to 45 ms in one test, but uploads got twice as slow and a second run didn't confirm the gain. I kept the defaults, because 50 ms doesn't matter next to a 20-second answer.

**Why is the image 2.67 GB? How would you shrink it?**
PyTorch alone is 817 MB, even the CPU-only build, which I chose to avoid the CUDA libraries. Then transformers, PyMuPDF, SciPy and the model. A multi-stage build wouldn't help much, because the bulk is runtime libraries. The real fix would be running the embedding model with ONNX Runtime instead of PyTorch, or a hosted embedding API. I haven't measured either.

**Why is Ollama not in Docker?**
It already runs on my laptop with the model downloaded, and on Docker Desktop a container gets no GPU anyway. For a server I'd either add an Ollama service to compose or use a hosted LLM. The app only calls `generate(prompt) -> str`, so that's a new class, not a rewrite.

**What would you change to run this for real users?**
- authentication, and documents per user;
- HTTPS behind a reverse proxy;
- a real database password and backups of both volumes;
- the API bound to localhost, or behind the proxy only;
- a GPU or hosted LLM for answer speed;
- JSON logs sent to a log system;
- schema migrations instead of `CREATE IF NOT EXISTS`.

## 10. Check yourself
1. Why are dependencies installed before `COPY . .`? What happens to the build if you edit `app/ask.py`? And if you edit `embeddings.py`?
2. Why does the API use `db:5432` in Docker but `localhost:5432` when run natively?
3. What do `depends_on: condition: service_healthy` and the Dockerfile's `HEALTHCHECK` each do?
4. How does a request id reach a log line written inside a worker thread?
5. Why must CORS be added after the logging middleware?
6. What happens to the data on `docker compose down` vs `docker compose down -v`?
7. Where did the extra search time in Docker come from, and how did you rule out the network?
8. Who can reach port 8000 with the default compose file, and how would you limit it?

## 11. After Week 8
- **Record the demo video** with [docs/demo-script.md](../demo-script.md), and add it and a screenshot to the README.
- **Cheap quality fixes the eval can prove** (carried from Week 7; rerun the answer eval after each):
  - the section-number citation clash;
  - tables as rows with headers;
  - dropping near-duplicate passages.
- Optional, from the roadmap: voice input.
