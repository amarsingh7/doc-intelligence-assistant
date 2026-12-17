# Build log, week by week

One file per roadmap week: what was built, how it works, what was measured, and how to answer interview questions from this code.
[progress.md](../../progress.md) has the short status; these files have the detail.

| Week | Topic | Status | Notes |
|---|---|---|---|
| 1 | PDF -> pages -> chunks | Done 2026-12-16, committed on branch `week-1-pdf-to-chunks` | [week-01-pdf-to-chunks.md](week-01-pdf-to-chunks.md) |
| 2 | FastAPI + PostgreSQL + Docker | Done 2026-12-17, committed on branch `week-2-api`, verified in Docker | [week-02-api-and-database.md](week-02-api-and-database.md) |
| 3 | Ingestion into the database | Done 2026-12-17, committed on branch `week-3-ingestion` | [week-03-ingestion.md](week-03-ingestion.md) |
| 4 | Embeddings + vector search | Done 2026-12-17, committed on branch `week-4-embeddings` | [week-04-embeddings-and-search.md](week-04-embeddings-and-search.md) |
| 5 | RAG + LLM answers with citations | Done 2026-12-17, committed on branch `week-5-rag` | [week-05-rag-answers.md](week-05-rag-answers.md) |
| 6 | Flutter app + chat history | Done 2026-12-17, committed on branch `week-6-flutter`. Web checked against the real backend; Android checked on a phone in Week 8. | [week-06-flutter-app.md](week-06-flutter-app.md) |
| 7 | Evaluation + reliability | Done 2026-12-17, committed on branch `week-7-evaluation` | [week-07-evaluation.md](week-07-evaluation.md), report: [evaluation-report.md](../evaluation-report.md) |
| 8 | Polish + deployment | Done 2026-12-17, committed on branch `week-8-polish` and merged into `master`. Backend runs in Docker; demo video not recorded yet. | [week-08-polish-and-deployment.md](week-08-polish-and-deployment.md), [README](../../README.md), [architecture](../architecture.md), [demo script](../demo-script.md) |
| After 8 | Quality fixes from the evaluation | Done 2026-12-17, committed on branch `quality-fixes` and merged into `master`. 33 -> 36/42 answerable. | [quality-fixes.md](quality-fixes.md), report [section 9](../evaluation-report.md#9-after-the-quality-fixes) |

## Sections in every week's file
1. **Goal**: where this week sits in the pipeline.
2. **What's in the repo**: each file, its job, and its main function.
3. **How it works**: the data flow with real example values, then each step.
4. **Design decisions**: what was chosen, why, and what it costs.
5. **What was measured**: real numbers only.
6. **Failure cases**: what breaks, and whether it's handled.
7. **Tests**: what each test proves.
8. **How to run it.**
9. **Interview questions**: short answers backed by this repo.
10. **Check yourself**: questions to answer without looking.
11. **Carried to next week.**
