# Week 6: Flutter app (upload, documents, chat with citations)

**Status:** code complete 2026-12-17 on branch `week-6-flutter`, not committed yet. Backend 132 tests, app 47 tests (+1 live test), all passing.
**Who wrote what:** all Week 6 code (backend chat history + CORS, the whole Flutter app, the tests) was written with Claude on Dec 17, and the checks against the real backend were run together.
- [ ] I have read `api_client.dart`, `documents_bloc.dart`, `chat_bloc.dart`, `chat_page.dart` and the new parts of `app/ask.py`, and can explain them.

## 1. Goal
A real client for the API: pick a PDF and upload it, see the documents, open one, ask questions, and see each answer with the pages it came from. Earlier questions are still there when you come back.
**Deliverable** (roadmap): Flutter + Bloc app with upload, document list and chat with citations.

```
Flutter app                                FastAPI backend (Weeks 2-5)
DocumentsPage --GET/POST/DELETE /documents--> documents + chunks (Postgres)
ChatPage      --GET /documents/{id}/messages-> chat history       (Postgres, new: messages table)
              --POST /ask--------------------> search -> prompt -> Ollama -> answer + citations -> saved
```

## Concepts from zero

| Term | Meaning | In this project |
|---|---|---|
| **Flutter** | Google's UI toolkit: one Dart codebase builds Android, iOS and web apps. Flutter draws every pixel itself instead of using the platform's buttons. | Flutter 3.38.10, Dart 3.10.9. Built for web here. Android is configured but not built yet; iOS needs a Mac. |
| **Widget** | A description of part of the screen (`Text`, `ListView`, `Scaffold`). The screen is a tree of widgets. When the data changes, Flutter calls `build` again and redraws what differs. | `DocumentsView`, `ChatView`, `_EntryView` (one question + answer) |
| **State** | The data the screen shows right now: the list, "uploading", the chat entries | `DocumentsState`, `ChatState` |
| **Bloc** | A pattern (and the `flutter_bloc` package) that keeps logic out of widgets. Widgets send **events** ("user asked X"). The bloc does the work and emits new **states**. Widgets rebuild from the state. | `DocumentsBloc`, `ChatBloc` |
| **Equatable** | Makes two objects equal when their fields are equal, not only when they are the same object | Bloc skips a state equal to the current one, and tests can compare whole states with `==` |
| **Dependency injection** | Code receives the things it uses instead of creating them, so tests can pass fakes | Widgets get the API with `context.read<DocumentApi>()`. `main.dart` provides the real `ApiClient`; tests provide a mock. |
| **Future / async** | A value that arrives later. `await` waits for it without freezing the screen. | Every API call. An answer's Future takes ~20 s to finish. |
| **Multipart upload** | The HTTP body format browsers use for file forms: the file bytes plus a name, separated by a boundary line | `POST /documents` with field `file`, the same as `curl -F file=@x.pdf` |
| **Origin** | Scheme + host + port of a web page: `http://localhost:53124` | Browsers treat `localhost` and `127.0.0.1` as **different** origins, and any port change too |
| **CORS** | Cross-Origin Resource Sharing. A browser lets a page read a response from **another** origin only if that server says it's allowed (`Access-Control-Allow-Origin`). Before a JSON `POST` it first sends an `OPTIONS` **preflight** to ask. | The web app (`localhost:<random port>`) calls the API (`127.0.0.1:8000`): without CORS the browser blocks it. Only browsers do this: the Android app and `curl` never send a preflight. |
| **`10.0.2.2`** | The Android emulator is a separate virtual device. Inside it, `127.0.0.1` is the emulator itself; `10.0.2.2` is a special address for the computer it runs on. | `defaultBaseUrl()` picks it on Android |
| **Cleartext traffic** | Plain `http://` (no TLS). Android 9+ and iOS block it by default. | Allowed for the local backend: `usesCleartextTraffic` (Android) and `NSAllowsLocalNetworking` (iOS). A deployed backend would use HTTPS. |
| **Unit / bloc / widget / live test** | Unit: one function. Bloc test: events in, states out. Widget test: builds screens in memory, taps and types, checks what's shown; no device needed. Live test: the real backend. | All four, section 7 |
| **Mock** | A fake object whose answers the test sets: `when(() => api.listDocuments()).thenAnswer(...)` | `MockDocumentApi` (mocktail) |

## 2. What's in the repo

### Backend changes

| File | Change |
|---|---|
| [backend/app/schema.sql](../../backend/app/schema.sql#L39) | New `messages` table: one row per question **and** its answer (`question`, `answer`, `found`, `citations` as JSONB, `created_at`), `document_id` with `ON DELETE CASCADE` |
| [backend/app/ask.py](../../backend/app/ask.py) | [`POST /ask`](../../backend/app/ask.py#L60) now saves each exchange with [`_save`](../../backend/app/ask.py#L108) and returns it with `id` and `created_at`. New [`GET /documents/{id}/messages`](../../backend/app/ask.py#L98): the chat history, oldest first. |
| [backend/app/main.py](../../backend/app/main.py#L55), [config.py](../../backend/app/config.py#L32) | CORS middleware. Allowed origins: `http://localhost` or `http://127.0.0.1` on any port (setting `CORS_ORIGIN_REGEX`). |
| [backend/tests/test_chat_history.py](../../backend/tests/test_chat_history.py) | **New.** 8 tests (section 7) |

### The Flutter app ([mobile/](../../mobile/))
Created with `flutter create --platforms android,ios,web`. Packages: `flutter_bloc` 9, `equatable` 3, `http` 1.7, `file_picker` 13; for tests `bloc_test` and `mocktail`.

| File | Job |
|---|---|
| [lib/main.dart](../../mobile/lib/main.dart) | Creates the `ApiClient`, provides it to every screen, and opens the documents screen |
| [lib/api/models.dart](../../mobile/lib/api/models.dart) | `Document`, `Citation`, `ChatMessage`, each with `fromJson` for the backend's snake_case JSON |
| [lib/api/api_client.dart](../../mobile/lib/api/api_client.dart) | [`DocumentApi`](../../mobile/lib/api/api_client.dart#L11): the 5 calls the app needs, as an interface. [`ApiClient`](../../mobile/lib/api/api_client.dart#L41) does them over HTTP; [`_send`](../../mobile/lib/api/api_client.dart#L92) turns every failure into an `ApiException` with a message a user can read. [`defaultBaseUrl`](../../mobile/lib/api/api_client.dart#L31) picks the backend address. |
| [lib/documents/documents_bloc.dart](../../mobile/lib/documents/documents_bloc.dart) | [`DocumentsBloc`](../../mobile/lib/documents/documents_bloc.dart#L98): load/refresh, upload, delete |
| [lib/documents/documents_page.dart](../../mobile/lib/documents/documents_page.dart) | The list: loading, error + Retry, empty, pull to refresh, delete with confirmation, "Upload PDF" button |
| [lib/chat/chat_bloc.dart](../../mobile/lib/chat/chat_bloc.dart) | [`ChatBloc`](../../mobile/lib/chat/chat_bloc.dart#L81): loads history, asks, retries |
| [lib/chat/chat_page.dart](../../mobile/lib/chat/chat_page.dart) | Question and answer bubbles, citation chips that open the passage, "not found" style, error + Retry, a banner for PDFs without text, details sheet |
| [lib/format.dart](../../mobile/lib/format.dart) | `plural` ("1 page", "3 pages") and `formatDate` |
| `android/.../AndroidManifest.xml`, `ios/Runner/Info.plist` | Internet permission, plain-http access to the local backend, app name "Doc Assistant" |
| [test/](../../mobile/test/) | 47 tests + 1 live test (section 7) |

About 930 lines of app code and 800 lines of tests (non-blank lines).

## 3. How it works

### The Bloc loop
```
 widget ──event──> Bloc ──await──> DocumentApi (ApiClient over HTTP, or a mock in tests)
   ^                 │
   └────state────────┘  (BlocBuilder rebuilds the widgets that read the state)
```
Widgets never call the API. They send events and draw states, so the logic can be tested without a screen, and the screens can be tested without a backend.

### One question, end to end (real values from the live test)
1. The user types "How many rooftop apiaries were studied?" and taps send. `ChatView` adds `QuestionAsked(text)` to the `ChatBloc`.
2. [`_ask`](../../mobile/lib/chat/chat_bloc.dart#L116) trims the text, ignores it if it's empty or another answer is on its way, and emits a state with a **pending** entry. The screen shows the question bubble, a spinner with "Reading the document… answers take about 20–30 seconds.", and disables the input.
3. `ApiClient.ask` sends `POST /ask` `{"question": "...", "document_id": "<the document's id>"}` and waits up to 200 s.
4. The backend does Week 5's search, prompt and generation, then **saves the exchange** in `messages` and returns the saved row (ids, passage text and scores left out):
   ```json
   {"id": "…", "document_id": "…", "question": "How many rooftop apiaries were studied?",
    "answer": "42 rooftop apiaries were studied across three cities over 18 months [1]. This number is consistent with passage [2] as well.",
    "found": true,
    "citations": [{"number": 1, "filename": "01_clean_paper.pdf", "page_number": 1, "chunk_index": …, "text": "…", "score": …},
                  {"number": 2, "filename": "01_clean_paper.pdf", "page_number": 1, "chunk_index": …, "text": "…", "score": …}],
    "created_at": "2026-12-17T…"}
   ```
5. The bloc replaces the pending entry with the answer. The screen shows the text and two chips, **[1] Page 1** and **[2] Page 1**. Tapping a chip opens a sheet with the passage text, the file name and its similarity score, so the reader can check the citation (Week 5 measured 3 wrong citations out of 24).
6. If the call fails, the entry becomes an error bubble with the server's message and a **Retry** button.

That took **20.9 s** in the live test; a "not found" answer took 17.1 s.

### Chat history
- Opening a chat sends `ChatStarted`; the bloc loads `GET /documents/{id}/messages` and shows the earlier exchanges, oldest at the top.
- The backend saves **after** the LLM answers, in a fresh connection (Week 5 rule: no connection held during the ~20 s of generation). A failed or timed-out answer is never saved.
- If the document is deleted while its answer is being written, the insert hits the foreign key and `/ask` returns 404 "Document not found." instead of a 500.
- Deleting a document deletes its chat (`ON DELETE CASCADE`).

### Errors the user sees
[`_send`](../../mobile/lib/api/api_client.dart#L92) and [`_errorMessage`](../../mobile/lib/api/api_client.dart#L109) turn every failure into one readable sentence:

| What happened | Message |
|---|---|
| Backend not running (connection refused) | "Can't reach the server at http://127.0.0.1:8000. Is the backend running?" |
| No reply in 30 s (200 s for `/ask`) | "The server took too long to answer. Please try again." |
| FastAPI error `{"detail": "..."}` | The detail as is, e.g. "Cannot reach Ollama at http://127.0.0.1:11434. Is it running?" (503) |
| Validation error (422, `detail` is a list) | "Invalid request: " + the first message |
| Anything else (e.g. a proxy's HTML page) | "The server returned an error (502)." |

### Where the backend is ([defaultBaseUrl](../../mobile/lib/api/api_client.dart#L31))
1. `--dart-define=API_URL=...` if given (a phone on Wi-Fi uses the computer's LAN address).
2. Android: `http://10.0.2.2:8000` (the emulator's name for the computer).
3. Otherwise `http://127.0.0.1:8000`. Not `localhost`: on this Windows machine `localhost` tries IPv6 first and cost 2 s per request (Week 4).

## 4. Design decisions

| Decision | Why | Cost |
|---|---|---|
| Bloc, one per screen | Logic is testable without widgets (section 7), and the roadmap asks for it | More files and boilerplate (events, states) than `setState` |
| The API behind an interface (`DocumentApi`) | Blocs and screens are tested with a mock: 47 tests in ~3 s, no backend | The interface must change with every new endpoint |
| Chat history stored **in the backend** | It survives an app restart or reinstall and is the same on every device, and the server already has every answer | Every user sees the same history: there are no user accounts |
| One row per question + answer, not per message | The API returns one exchange per `/ask`, and the screen shows them as pairs | Multi-turn follow-ups ("and in 2024?") would need the earlier turns in the prompt; not built |
| Citations saved as a **JSONB copy** (with the passage text) | An old answer stays checkable even if the document is re-chunked later, and reading history needs no join | Passage text is stored twice (chunks + messages) |
| Save only after a successful answer | Nothing half-written; a retry doesn't leave a failed row behind | A question that failed isn't kept on the server (the app keeps it on screen with Retry) |
| One question at a time | The CPU answers one question in ~20 s; two at once would both slow down (Week 5). The input is disabled while waiting. | Users can't queue questions |
| No streaming; a pending bubble with the expected wait | Simple API. On this CPU the first token comes after ~14 s of reading the prompt anyway (Week 5), so streaming would only hide the ~5 s of writing. | A long wait with no partial text |
| Client timeout 200 s for `/ask` | Longer than the backend's 180 s LLM timeout, so the user sees the backend's explanation, not a bare timeout | A hung server takes 200 s to notice |
| Errors become one readable sentence | Users see "Is the backend running?" instead of `SocketException: errno 10061` | Raw details are lost on screen (the backend log has them) |
| Decode the response as UTF-8 ourselves | FastAPI sends `application/json` without a charset; `http`'s `response.body` would then guess Latin-1 and turn "résumé" into "rÃ©sumÃ©". A test checks this. | None |
| CORS only for `localhost`/`127.0.0.1`, any port | `flutter run -d chrome` uses a random port. `*` would let **any website** open in the browser call the local API and read the documents. | A deployed web app needs its origin added (`CORS_ORIGIN_REGEX`) |
| Plain `http` allowed on Android and iOS | The local backend has no TLS certificate | `usesCleartextTraffic="true"` allows http to **every** host, not only the backend. A release would use HTTPS (or an Android network-security config limited to the dev hosts). |
| Upload picks bytes into memory | Simple with `file_picker` on web and mobile | Fine up to the backend's 20 MB limit; large files would need streaming |

## 5. What was measured
- **Live contract test** ([live_backend_test.dart](../../mobile/test/live_backend_test.dart)): the app's real `ApiClient` against the real backend, Postgres and Ollama. Upload `01_clean_paper.pdf` -> listed first -> answer "42 rooftop apiaries were studied…" citing 2 passages, both page 1, in **20.9 s** -> "Who won the 2022 football World Cup?" -> `found: false`, no citations, in **17.1 s** -> history returned both, in order -> delete -> history 404. Whole test 38 s. One run, and Ollama was not restarted first, so these are not controlled timings (Week 5's eval numbers are).
- **CORS preflight** against the running server: origin `http://localhost:53124` -> 200 with `access-control-allow-origin: http://localhost:53124`; origin `https://evil.example` -> 400.
- **In a real browser:** the compiled web app, served from `http://127.0.0.1:8080` and opened in headless Chrome, showed "01_clean_paper.pdf, 4 pages · 12 passages" from the backend. So the browser accepted the CORS headers.
- **Web build:** `flutter build web` 55 s; `main.dart.js` 2.5 MB, 30 MB in total with Flutter's rendering engine files.
- **Tests:** app 47 passing in ~3 s, plus the live test (skipped unless `LIVE_API_URL` is set). Backend 132 (+8). `flutter analyze`: no issues.
- **Do the new tests catch bugs?** Undoing the two bloc fixes (section 6) made exactly the 2 tests written for them fail.
- Widget tests at a 360 × 640 screen (a small phone) with a very long file name and a long answer with 5 citations: no layout overflow (Flutter tests fail on overflow).
- **Not verified:** the app was **not run on the Android emulator or a phone** (no Android build was attempted), and iOS needs a Mac. Android-specific settings (`10.0.2.2`, cleartext) are configured but untested on a device.

## 6. Failure cases

| Case | What happens | Handled? |
|---|---|---|
| Backend not running | Documents screen: "Can't reach the server at … Is the backend running?" + Retry | Yes, tested |
| Ollama not running | `/ask` 503 -> error bubble with the backend's message + Retry; history and upload still work | Yes (widget test with a fake message; the 503 itself was verified in Week 5) |
| Answer takes over 200 s | "The server took too long to answer." + Retry | Yes. Not tested (it would need a 200 s wait or a fake clock). |
| Upload not a PDF / too big / corrupted | Snackbar "Upload failed: " + the backend's reason | Yes, tested |
| Scanned PDF (no text) | Upload snackbar says it can't be searched; chat shows a banner and disables the input | Yes, tested |
| **Retry tapped while another answer is pending** | Was a bug: the bloc removed the failed question, then refused to ask it ("one at a time"), so it vanished | **Fixed** (found re-reading the bloc for its tests): Retry is disabled while waiting, and the bloc ignores it. Tested. |
| **Pull to refresh during an upload** | Was a bug: the refresh could already list the new document, then the upload added it again (shown twice) | **Fixed**: the upload replaces a document with the same id. Tested. |
| Upload after the first load failed | Was: the list showed only the new document | **Fixed**: it reloads the full list. Tested. |
| Document deleted while its answer is being written | `/ask` 404 "Document not found." instead of a 500 from the foreign key | Yes, backend test |
| User leaves the chat while waiting | The request still finishes and the backend saves the answer; it appears next time the chat opens | By design; not tested |
| Same snackbar text twice ("Upload failed" twice) | A `noticeCount` that always goes up, so the second one still shows | Yes; not tested |
| Phone on Wi-Fi | The backend listens on `127.0.0.1` only, so a phone can't reach it | Not handled by default: run uvicorn with `--host 0.0.0.0` and pass `API_URL`. Untested. |
| Anyone who can reach the API | Sees all documents and all chats: no login | **Not handled.** Fine on one laptop; a deployment needs auth. |
| Questions across all documents (`document_id` empty) | Saved with `document_id` NULL; the app has no screen for them | Not shown in the app |

## 7. Tests
App: 47 tests, no backend needed (`flutter test`, ~3 s). Backend: 132.

| Test file | Proves |
|---|---|
| `test/api/models_test.dart` | JSON parsing: unknown fields ignored, microsecond timestamps, `"score": 1` (an int in JSON) still read as a double, `no_text` -> `hasText` false |
| `test/api/api_client_test.dart` | Each call's method, URL and body (multipart field `file`, JSON for `/ask`, 204 for delete); UTF-8 without a charset; the 4 error messages (detail string, 422 list, non-JSON 502, server down); `10.0.2.2` on Android, `127.0.0.1` elsewhere |
| `test/documents/documents_bloc_test.dart` | First load: spinner then list, or the error; failed refresh keeps the list and stops the refresh spinner; upload prepends + the right notice (including no text); no duplicate after a refresh; reload after a failed first load; second upload ignored; failed upload; delete and failed delete |
| `test/chat/chat_bloc_test.dart` | History loads, or says why not; a question asked while history loads is kept; question shown at once then answered (trimmed); empty question ignored; second question while waiting ignored; failed then retried; retry while waiting keeps the failed question |
| `test/documents/documents_page_test.dart` | Empty state; list with "3 pages · 12 passages" and "1 page" for a scanned PDF; server down -> Retry -> list; delete asks first, then removes + snackbar; cancel keeps it; small phone screen; tapping opens the chat |
| `test/chat/chat_page_test.dart` | History with citation chip -> passage sheet with page and score; not-found style without chips; asking disables input and shows progress, then the answer; error -> Retry -> answer; scanned PDF banner + disabled input; history failure -> Retry; small screen with 5 chips; details sheet |
| `test/live_backend_test.dart` | The whole contract against the real backend (section 5). Skipped by default. |
| `backend/tests/test_chat_history.py` | Answers saved in order with their citations; history is per document; a document without text is saved as not found without calling the LLM; failed answers (503) aren't saved; deleting a document deletes its chat; document deleted while answering -> 404; unknown document -> 404; CORS preflight allowed for `http://localhost:53124`, refused for `https://evil.example` |

## 8. How to run it
```
docker compose up -d db                     # repo root
# Ollama running? curl http://127.0.0.1:11434/api/version
cd backend; uvicorn app.main:app --reload   # wait ~20 s for "Application startup complete"

cd mobile
flutter pub get
flutter run -d chrome                       # web
flutter emulators --launch Medium_Phone_API_36.1; flutter run   # Android emulator (not tried yet)

flutter analyze
flutter test                                # 47 tests, no backend needed
$env:LIVE_API_URL = "http://127.0.0.1:8000"; flutter test test/live_backend_test.dart   # real backend + Ollama, ~40 s
flutter build web                           # ~1 min, output in mobile/build/web
```

## 9. Interview questions

**Walk me through what happens when the user asks a question.**
The chat screen adds a `QuestionAsked` event. The bloc shows the question with a progress bubble at once and disables the input, then calls `api.ask`. The backend retrieves 3 passages, prompts the local LLM, saves the question, answer and citations in Postgres and returns that row. The bloc swaps the progress bubble for the answer with chips like "[1] Page 1". Tapping a chip shows the passage, so you can check the citation yourself. About 20 seconds on my laptop.

**Why Bloc?**
It separates "what happened" (events) from "what to show" (states), and the logic lives in a class with no widgets. So I test the logic with events in and states out, and the screens with a mock API, with no device or backend, in 3 seconds. The cost is boilerplate: events and states for every screen.

**How do you test the app without the backend?**
The blocs depend on an interface, `DocumentApi`, not on HTTP. Tests give them a mocktail mock that answers whatever the test says, including errors and answers that arrive later (a `Completer`), so I can check the "waiting" screen. The HTTP client itself is tested with `http`'s `MockClient`. And one live test runs the real client against the real backend, to catch JSON that doesn't match.

**What is CORS, and why did your backend need it?**
A browser only lets a page read a response from another origin (scheme, host, port) if that server allows it. The Flutter web app runs on `localhost` with a random port and calls `127.0.0.1:8000`: a different origin, so the browser first sends an `OPTIONS` preflight, and without the right header it blocks the call. The Android app isn't a browser, so CORS doesn't apply there. I allow only `localhost` and `127.0.0.1`, not `*`: with `*`, any website you visit could read your local documents through the API. CORS isn't security for the server, though: curl ignores it. It protects users' browsers.

**Why `10.0.2.2`?**
The emulator is its own virtual device with its own network. Inside it, `127.0.0.1` is the emulator, not my computer. `10.0.2.2` is the emulator's alias for the computer. A real phone needs the computer's LAN address, and the backend has to listen on `0.0.0.0`.

**Why store chat history on the server?**
The server already has every answer, and it's then the same after a reinstall or on another device. Each row is one question and answer with the citations as JSONB, a copy of the passage text, so an old answer stays checkable even if I change chunking later. Only successful answers are saved, after generation, without holding a database connection during the 20-second LLM call. The trade-off: no user accounts yet, so everyone shares the history.

**Answers take 20 seconds. What did you do about the user experience?**
The question appears immediately with a progress bubble that says how long to expect, and the input is disabled so nobody fires five questions at a CPU that answers one at a time. Errors say what to do ("Is Ollama running?") with a Retry button. I didn't stream tokens: on this CPU the model spends ~14 of the 20 seconds reading the prompt before the first token, so streaming would only hide the last few seconds. With a GPU or hosted model, streaming would be worth it.

**Tell me about a bug you found.**
Re-reading the blocs before writing their tests, I found two race conditions. Bloc handles events concurrently by default. If an answer failed and the user asked a second question, tapping Retry on the first removed it and then hit my "one question at a time" check, so the question just vanished. And pulling to refresh during an upload could list the new document twice. I fixed both and wrote a test for each. To be sure the tests really catch them, I undid each fix and saw exactly those tests fail.

**What happens if the user leaves the chat screen while waiting?**
The bloc is closed, but the HTTP request isn't cancelled, so the backend finishes and saves the answer. Next time the chat opens, the answer is in the history. That's one reason history lives on the server.

**What would you change before shipping it?**
HTTPS and remove the cleartext exceptions; user accounts so people only see their own documents; a hosted LLM or a GPU for speed (and then streaming); run it on real devices; and Week 7's reliability work: more eval questions and the known answer failures (tables, contradictions).

## 10. Check yourself
1. Draw the Bloc loop for uploading a PDF: which event, which states, what does the button show while uploading?
2. Why does the app use `10.0.2.2` on Android but `127.0.0.1` on web, and why not `localhost`?
3. Which requests need CORS, and why doesn't the Android app need it?
4. Why is `/ask`'s client timeout 200 s and not 30 s like the others?
5. What does the backend do if the document is deleted while the LLM is writing its answer?
6. Why are citations stored as a JSONB copy instead of chunk ids?
7. What were the two race conditions, and why did they exist at all?
8. How do you know the new tests can fail?

## 11. Carried to Week 7
- Run on the Android emulator (accept SDK licences: `flutter doctor --android-licenses`) and, if possible, a phone on Wi-Fi (`--host 0.0.0.0`, `API_URL`).
- Roadmap Week 7 (evaluation + reliability): grow the question set toward 30; Week 5's open answer failures (q15 tables, q19 contradictions, wrong citations); test prompt injection; latency report.
- Maybe: show questions asked across all documents; multi-turn follow-ups.
