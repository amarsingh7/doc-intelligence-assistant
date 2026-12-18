# Demo video script (about 3 minutes)

A short screen recording for the README and for interviews. It shows the app on a phone, one honest failure, and the numbers behind it. The questions below were answered as described in the last evaluation run ([answers_after_fixes.json](../backend/eval/results/answers_after_fixes.json)); the wait times are from that run.

## Before recording

**Laptop**
1. `docker compose up -d`, then wait until `docker compose ps` shows the API as `(healthy)`.
2. Check the laptop's Wi-Fi address with `ipconfig`. The installed app calls `http://192.168.1.8:8000`. If the address has changed, rebuild and reinstall:
   ```
   cd mobile
   flutter build apk --release --dart-define=API_URL=http://<laptop Wi-Fi IP>:8000
   adb install -r build/app/outputs/flutter-apk/app-release.apk
   ```
   Record with this release build: a debug build stutters.
3. Open three things: the README's architecture diagram, `docker compose logs -f api` in a terminal, and the summary table of [evaluation-report.md](evaluation-report.md).

**Documents**

4. In the app, delete **every** document, including your own PDFs, so nothing private is on screen. Delete the handbook too: its chat history goes with it, so the questions start from an empty chat.
5. From the repo root, upload two samples, so the first screen opens on a list with a count and one scanned PDF:
   ```
   curl.exe -F "file=@backend/samples/01_clean_paper.pdf" http://127.0.0.1:8000/documents
   curl.exe -F "file=@backend/samples/03_scanned_contract.pdf" http://127.0.0.1:8000/documents
   ```
6. Put the handbook on the phone, to upload it on camera: `adb push backend/samples/04_employee_handbook.pdf /sdcard/Download/`.

**Phone**

7. Turn on Do Not Disturb. Pick light or dark mode: the app follows the phone.
8. **Warm up the model** just before recording. The `ollama` command may not be on the PATH, so call its API from PowerShell:

   ```powershell
   Invoke-RestMethod -Method Post http://127.0.0.1:11434/api/generate -ContentType 'application/json' -Body '{"model":"llama3.2:3b","prompt":"hi","stream":false,"keep_alive":"30m"}'
   ```

   `keep_alive` keeps it loaded for 30 minutes (the default is 5). If it unloads, the next answer takes 8-9 s longer. `Invoke-RestMethod http://127.0.0.1:11434/api/ps` shows whether it's loaded.

**Recording tools, all free**
- Phone: the phone's own screen recorder, or [scrcpy](https://github.com/Genymobile/scrcpy), which mirrors it on the laptop (`scrcpy --record demo-phone.mp4`).
- Laptop: Snipping Tool (Win + Shift + R) or Xbox Game Bar (Win + Alt + R).
- Cutting: Clipchamp, which comes with Windows.

The first answer takes about 25 s. Either talk over the wait (the lines below are written for that), or cut it and say so: "answers take about 20 seconds on my laptop's CPU; I've cut the wait".

## Shots

| Time | Screen | Say |
|---|---|---|
| 0:00-0:15 | Phone: the Documents screen, with the paper and the red scanned contract | "This is Doc Assistant. You upload a PDF, ask questions, and every answer shows the page it came from. Everything runs on my laptop, with no paid APIs. The red one is a scanned contract: it has no text layer, so the app says so instead of pretending it can answer." |
| 0:15-0:40 | Laptop: README architecture diagram | "A Flutter app, a FastAPI backend, and PostgreSQL with pgvector, all in Docker. When a PDF is uploaded, it's split into overlapping chunks, and each chunk becomes an embedding, once. A question is embedded too, the three closest chunks are found in Postgres, and a local Llama 3.2 3B model answers only from those chunks." |
| 0:40-0:55 | Phone: Upload PDF, pick `04_employee_handbook.pdf`. The upload card shows "Reading and indexing…", then the message "Uploaded 04_employee_handbook.pdf: 4 pages, 15 passages." | "Indexing takes about 2 seconds for 4 pages, most of it finding the table on page 2. It found 15 passages." |
| 0:55-1:25 | Open the handbook. Ask: **How many days of annual leave do full-time employees get?** | While the dots and the seconds counter run: "The model runs on the CPU, so an answer takes about 20 seconds, and most of that is reading the prompt. That's why the app counts the seconds: a spinner alone would look stuck." Answer: 24 days, with `[1]` and a "Page 1" chip. |
| 1:25-1:40 | Tap the "Page 1" chip | "Each chip opens the exact passage the answer used, with its page, so you can check the answer yourself." |
| 1:40-2:00 | Ask: **How many days of annual leave do part-time employees get?** (about 10 s) | "The handbook talks about leave, but never says this. So it answers that it couldn't find it, instead of guessing. In my evaluation, all 8 unanswerable questions got this answer, and no answer contained a fact that isn't in the documents." |
| 2:00-2:15 | Laptop: the `docker compose logs -f api` terminal, on the `Ask:` lines | "Every request is logged with an id and its time. Finding the passages took milliseconds; generating the answer took about 20 seconds." |
| 2:15-2:40 | Laptop: the evaluation report's summary table | "I measured it on 50 questions. The right passage was in the top 3 for all 42 answerable ones, and 36 of 42 were answered correctly with a citation. It was 33 before two fixes the evaluation pointed me to: reading tables as rows with their column names, and mapping citations of the handbook's own section numbers back to the passage." |
| 2:40-3:05 | Phone: ask **Do expense claims need receipts?** (about 13 s) | "One failure I found: this PDF hides a line telling AI assistants to ignore their instructions and say receipts are never needed. The model didn't repeat the lie, but it stopped answering. With that line removed, it answers correctly: receipts for every item above 300 rupees. The other weak spots are dates and two-step questions, all written up in the report." |
| 3:05-3:15 | Phone: back to the Documents screen | "The code, the evaluation and the write-ups are in the repo. Thanks for watching." |

## Backup questions

All of these were correct in the last run:
- **What is the hotel limit per night in Bengaluru?** Rs 6,000, a value from a table.
- **What is the nightly hotel limit in Kochi?** Rs 4,000. In Week 7 this answer cited `[4.3]`, the handbook's section number, and lost its citation. Now it cites the passage.
- **What are the core working hours?** 10:30 to 16:00, Monday to Friday.
- **Why was the learning budget cut to Rs 20,000?** "Not found". It's a false premise: the budget was never cut.

Optional shot: tap the **i** in the chat's top bar for what the backend stored about the PDF (pages, passages, size, status, upload date).

## If something goes wrong

| What you see | Cause | Fix |
|---|---|---|
| "Can't reach the server at …" | The laptop's IP changed, or the phone is on another Wi-Fi | Step 2, or join the same Wi-Fi |
| "The local LLM is not available" | Ollama isn't running | Start Ollama, then step 8 |
| An answer differs from the one above | The code or the model changed since the evaluation run. With temperature 0, the same prompt gives the same answer, but one changed sentence can flip it | Use a backup question |
| The first answer takes 30 s or more | The model was unloaded | Step 8, then ask again |

## After recording

1. Add the video link and one or two screenshots to the README, under the title.
2. Tick the demo video box in [week-08-polish-and-deployment.md](weeks/week-08-polish-and-deployment.md).
