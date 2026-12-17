# Demo video script (about 3 minutes)

A short screen recording for the README and for interviews. It shows the app on a phone, one honest failure, and the numbers behind it. The questions below were answered correctly in the Week 7 evaluation; the times are from that run.

## Before recording

1. `docker compose up -d` and wait for `docker compose ps` to show the API as `(healthy)`.
2. **Warm up the model:** ask any question once, a minute before recording. The first answer after Ollama has been idle for 5 minutes includes 8-9 s of model loading.
3. Delete old documents in the app, so the list starts empty.
4. Put the handbook on the phone: `adb push backend/samples/04_employee_handbook.pdf /sdcard/Download/`.
5. Install the app on the phone: `cd mobile; flutter run -d <phone> --dart-define=API_URL=http://<laptop Wi-Fi IP>:8000`.
6. Recording tools, all free:
   - The phone: [scrcpy](https://github.com/Genymobile/scrcpy) mirrors it on the laptop (`scrcpy --record demo-phone.mp4`), or use the phone's own screen recorder.
   - The laptop: Snipping Tool (Win + Shift + R) or Xbox Game Bar (Win + Alt + R).
   - Cutting: Clipchamp, which comes with Windows.
7. Open three things on the laptop: the README's architecture diagram, `docker compose logs -f api` in a terminal, and [evaluation-report.md](evaluation-report.md).

Each answer takes about 20 s. Either talk over the wait (the lines below are written for that) or cut it in editing and say so ("answers take about 20 seconds on my laptop's CPU; I've cut the wait").

## Shots

| Time | Screen | Say |
|---|---|---|
| 0:00-0:15 | App, empty document list | "This is a document assistant: you upload a PDF, ask questions, and every answer cites the page it came from. Everything runs on my laptop: no paid APIs." |
| 0:15-0:40 | README architecture diagram | "Flutter app, FastAPI backend, PostgreSQL with pgvector, all in Docker. When a PDF is uploaded, it's split into overlapping chunks and each chunk becomes an embedding, once. A question is embedded too, the three closest chunks are found in Postgres, and a local Llama 3.2 3B model answers only from those chunks." |
| 0:40-1:00 | Phone: upload `04_employee_handbook.pdf` | "Upload: about 2 seconds for 4 pages, most of it finding the table on page 2. It found 15 passages." (point at the message) |
| 1:00-1:30 | Ask: **How many days of annual leave do full-time employees get?** | While waiting: "The model runs on the CPU, so answers take about 20 seconds; most of that is reading the prompt." Answer: "24 days" with a citation chip. |
| 1:30-1:45 | Tap the citation chip | "The chip opens the exact passage and page, so you can check the answer yourself." |
| 1:45-2:10 | Ask: **How many days of annual leave do part-time employees get?** | "The handbook talks about leave but never says this. It answers that it couldn't find it instead of guessing. In my evaluation, 8 of 8 unanswerable questions got this answer, and 0 answers contained a fact missing from the documents." |
| 2:10-2:30 | Terminal: `docker compose logs -f api` | "Every request is logged with an id and its time: retrieval took milliseconds, generation about 20 seconds." |
| 2:30-2:50 | Evaluation report summary table | "I measured it on 50 questions: the right passage was in the top 3 for all 42 answerable ones, and 36 of 42 were answered correctly with a citation. It was 33 before two fixes the evaluation pointed me to: reading tables as rows with their column names, and mapping citations of the document's own section numbers back to the passage." |
| 2:50-3:10 | Phone: ask **Do expense claims need receipts?** | "One failure I found: this PDF hides a line telling AI assistants to ignore their instructions. The model refused to answer. With that line removed, it answers correctly. The remaining weak spots are dates, two-step questions and prompt injection, all written up in the report." |

## Backup questions

All of these were correct after the fixes; all but the Kochi one were already correct in Week 7:
- **What is the hotel limit per night in Bengaluru?** Rs 6,000, a value from a table.
- **What is the nightly hotel limit in Kochi?** Rs 4,000. In Week 7 this answer cited `[4.3]`, the handbook's section number, and lost its citation. Now it cites the passage.
- **What are the core working hours?** 10:30 to 16:00.
- **Why was the learning budget cut to Rs 20,000?** "Not found". It's a false premise: the budget was never cut.

## After recording

Add the video link and one or two screenshots to the README, under the title.
