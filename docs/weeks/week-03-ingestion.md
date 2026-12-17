# Week 3: Ingestion into the database

**Status:** code complete 2026-12-17 on branch `week-3-ingestion`, 53 tests passing against Docker Postgres, not committed yet.
**Who wrote what:** all Week 3 code and the evaluation questions were written with Claude (Dec 17).
- [ ] I have read the new `upload_document` in `app/documents.py` and `clean_text` in `chunker.py`, and can explain them.

## 1. Goal
Connect Week 1 to Week 2. Uploading a PDF now also extracts, cleans and chunks it, and stores the chunks in Postgres, ready for embeddings in Week 4.
**Deliverable** (roadmap): upload a PDF, then inspect its stored chunks and metadata.

```
POST /documents
  -> check size and %PDF- header
  -> read pages (PyMuPDF)  -> clean text -> chunk      (no database work yet)
  -> one transaction: INSERT document, INSERT chunks, write PDF to disk
GET /documents/{id}/chunks   -> inspect what was stored
```
Also started this week: the **evaluation question set** (19 questions) that Week 7 will use to measure retrieval.

## 2. What's in the repo

| File | Change |
|---|---|
| [backend/app/schema.sql](../../backend/app/schema.sql) | New `chunks` table, linked to `documents` with `ON DELETE CASCADE` |
| [backend/app/documents.py](../../backend/app/documents.py) | [`upload_document`](../../backend/app/documents.py#L46) now ingests. `status` is `ready` or `no_text`. Every document response has `chunk_count`. New [`GET /documents/{id}/chunks`](../../backend/app/documents.py#L107). |
| [backend/chunker.py](../../backend/chunker.py) | New [`clean_text`](../../backend/chunker.py#L22). `_check_sizes` became public `check_chunk_sizes` so settings can reuse it. |
| [backend/extract.py](../../backend/extract.py) | The page loop moved into [`read_pages(doc, source)`](../../backend/extract.py#L34), so the API can read a PDF straight from uploaded bytes |
| [backend/app/config.py](../../backend/app/config.py) | New `CHUNK_SIZE` (800) and `CHUNK_OVERLAP` (100) settings, checked at startup |
| [backend/app/main.py](../../backend/app/main.py) | Logging set up so the "Ingested ..." line appears in the server output |
| [backend/eval/questions.json](../../backend/eval/questions.json) | 19 evaluation questions with exact evidence quotes and pages |
| [backend/tests/test_eval_questions.py](../../backend/tests/test_eval_questions.py) | Checks every evidence quote really is on the listed pages (20 tests) |
| [backend/tests/test_api.py](../../backend/tests/test_api.py) | 3 new tests (chunks endpoint, scanned PDF, chunk settings); delete test now checks chunks too |
| [backend/tests/test_chunker.py](../../backend/tests/test_chunker.py) | 4 `clean_text` cases |
| [backend/samples/README.md](../../backend/samples/README.md) | Fixed: the hive-cap fact is on page 3, not 4. Noted the report's self-contradiction. |

### API changes

| Endpoint | Change |
|---|---|
| `POST /documents` | Ingests on upload. `status`: `ready` (has chunks) or `no_text` (scanned, 0 chunks). Adds `chunk_count`. |
| `GET /documents`, `GET /documents/{id}` | Add `chunk_count` |
| `GET /documents/{id}/chunks` | **New.** `[{"chunk_index", "page_number", "text"}, ...]` in order; 404 for an unknown document |
| `DELETE /documents/{id}` | Same call; now also removes the chunks (via the database, not our code) |

Real response from `GET /documents/{id}/chunks` (text shortened):
```json
[{"chunk_index": 0, "page_number": 1, "text": "Q3 Regional Sales Report Fictional report for RAG testing. Prepared by the Finance team, O..."},
 {"chunk_index": 7, "page_number": 2, "text": "Regional revenue summary The table below shows revenue, growth and headcount by region. Re..."}]
```

## 3. How it works

### Upload, step by step ([documents.py](../../backend/app/documents.py#L46))
1. Read at most the size limit + 1 byte (413 if too big). Same as Week 2.
2. `_read_pdf`: check the `%PDF-` header, open the bytes with PyMuPDF, count pages, and `read_pages` for the text (400 if unusable).
3. Make the document id in Python (`uuid4()`), so the chunks can be tagged with it before anything is saved.
4. `chunk_pages(...)` with `CHUNK_SIZE`/`CHUNK_OVERLAP` from settings. Each page's text goes through `clean_text` first.
5. `status = "ready"` if there are chunks, else `"no_text"`.
6. **One transaction:** `INSERT` the document, `INSERT` all chunks (`executemany`), write the PDF to disk. Any failure rolls back everything: no half-ingested document.
7. Log `Ingested <file>: <pages>, <pages with text>, <chunks>, <status>, <ms>`, and return the document with `chunk_count`.

Steps 2-5 do the slow work (parsing, chunking) **before** the transaction opens, so the transaction holds only quick writes. This matters more in Week 4, when computing embeddings takes much longer.

### The `chunks` table ([schema.sql](../../backend/app/schema.sql))
```sql
CREATE TABLE chunks (
    id           bigint  GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id  uuid    NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    chunk_index  integer NOT NULL,
    page_number  integer NOT NULL,
    text         text    NOT NULL,
    UNIQUE (document_id, chunk_index)
);
```
- `REFERENCES documents (id)` is a **foreign key**: a chunk can't point to a document that doesn't exist.
- `ON DELETE CASCADE`: deleting a document deletes its chunks in the same statement. No cleanup code, and no orphan chunks.
- `UNIQUE (document_id, chunk_index)`: a document can't have two chunk 3s. Postgres also builds an **index** on it, which makes "all chunks of document X, in order" fast.
- `GENERATED ALWAYS AS IDENTITY`: Postgres numbers the rows itself (the modern form of `serial`).
- Week 4 adds an `embedding vector(...)` column here.

### Chunk counts with a LEFT JOIN ([documents.py](../../backend/app/documents.py#L40))
```sql
SELECT d.*, count(c.id) AS chunk_count
FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
GROUP BY d.id
```
- A plain `JOIN` would **drop** documents that have no chunks (the scanned PDF). `LEFT JOIN` keeps them, with `count(c.id) = 0`.
- `GROUP BY d.id` is enough because `id` is the primary key, so every other column of `d` is fixed per group.
- The count is computed on every request instead of stored, so it can never be out of date.

### Text cleaning ([`clean_text`](../../backend/chunker.py#L22))
1. **Unicode NFKC normalisation:** ligatures and look-alike characters become plain ones (`ﬁ` -> `fi`, non-breaking space -> space), so search matches what people type.
2. **Remove control characters**, especially NUL (`\x00`). PostgreSQL refuses to store NUL in a `text` column, so one stray NUL would make the whole upload fail.
3. **Re-join words hyphenated across a line break:** `infor-\nmation` -> `information`.
4. **Collapse whitespace** (the Week 1 step).

### The evaluation set ([questions.json](../../backend/eval/questions.json))
Each question records the document, the question, the expected answer, **exact evidence quotes**, and the **pages** those quotes are on:
```json
{"id": "q02", "document": "01_clean_paper.pdf", "question": "By how much did vegetable yield increase near the hives?",
 "answer": "23 percent within 500 metres of hives",
 "evidence": ["increased vegetable yield by 23 percent", "Yield rose by 23 percent within 500 metres"], "pages": [1, 3]}
```
- **Unanswerable** questions (`answer: null`, no evidence) test whether the assistant says "not in the document" instead of inventing an answer.
- **q19 is a deliberate contradiction:** page 1 says sales grew in all four regions; the page 2 table shows West shrank. A good answer mentions both.
- [`test_eval_questions.py`](../../backend/tests/test_eval_questions.py) checks that each quote really appears in the cleaned text, on exactly the listed pages. In Week 7, "did search find the right passage?" becomes "does a top-K chunk contain an evidence quote?": automatic, no hand-labelling.

## 4. Design decisions

| Decision | Why | Cost |
|---|---|---|
| Ingest during the upload request | Simple; under 100 ms for the samples | Big PDFs and Week 4 embeddings will make uploads slow. Then: return quickly with `status: processing` and ingest in the background. |
| Parse and chunk before opening the transaction | A transaction holds locks and a connection; keep it to fast writes only | The id must be made in Python, not by Postgres |
| Keep scanned PDFs, with `status: no_text` | The app can show the document and explain why it can't be searched; OCR could process it later | A user can upload a document that can't answer anything, so the Flutter app must show the status |
| Separate `chunks` table with `ON DELETE CASCADE` | Deletion can't leave orphan chunks, and needs no extra code | None |
| `UNIQUE (document_id, chunk_index)` | Stops duplicate chunks and provides the index for ordered reads | None |
| `executemany` for chunk inserts | Readable; psycopg 3 pipelines the inserts (sends them all without waiting for each reply) | For thousands of chunks, `COPY` would be faster |
| `chunk_count` computed by `LEFT JOIN`, not stored | Always correct | Counting on every list request; fine at this size |
| Chunk settings validated at startup | A wrong `CHUNK_OVERLAP` stops the server immediately, not on the first upload | None |
| NFKC normalisation | Ligatures from LaTeX/Word PDFs would otherwise break keyword matching | Changes some symbols: `²` -> `2`, `½` -> `1⁄2` |
| Join line-end hyphens | Real PDFs split long words across lines | A genuinely hyphenated word that breaks at a line end loses its hyphen: `well-\nknown` -> `wellknown` |
| Evidence as exact quotes plus pages, checked by a test | Week 7 can score retrieval automatically. The test catches typos and wrong pages in the set. Writing the set against the real PDF text also exposed a wrong page in `samples/README.md`. | Quotes must match the cleaned text character for character |

## 5. What was measured
- Tests: **53 passed** in 2.4 s against Docker Postgres: Week 1's 14 + 4 `clean_text` cases + 15 API + 20 evaluation-set checks.
- Ingestion on upload (server log, Docker database, time from reading the upload to commit):

| PDF | Pages | Pages with text | Chunks | Status | Time |
|---|---|---|---|---|---|
| 01_clean_paper | 4 | 4 | 12 | ready | 89 ms |
| 02_two_column_table | 2 | 2 | 8 | ready | 74 ms |
| 03_scanned_contract | 2 | 0 | 0 | no_text | 18 ms |

- Chunk counts match the Week 1 CLI (12, 8, 0), and 300/50 settings give 35 chunks, as measured in Week 1.
- Delete: 204, then 0 chunks left in Postgres for that document (cascade works).
- Invalid `CHUNK_OVERLAP=900`: the server refuses to start with `overlap must be >= 0 and smaller than chunk_size`.
- Text cleaning **changed nothing on the sample PDFs**: both are plain ASCII, with no ligatures or line-end hyphens. The cleaning is tested with made-up strings instead.
- Evaluation set: 19 questions over 2 PDFs: 16 answerable and 3 unanswerable. q19 is a deliberate contradiction; q02 and q19 each need two pages.

## 6. Failure cases

| Case | What happens | Handled? |
|---|---|---|
| Scanned PDF | Stored with `status: no_text`, 0 chunks, warnings in the log | Yes, tested |
| Text containing NUL bytes | Removed by `clean_text`; without that, the chunk INSERT would fail | Yes (unit test, not with a real PDF) |
| PDF that's half scans, half text | Text pages are chunked, image pages silently skipped; status is `ready` | Partly: the log shows "pages with text" vs pages, but the status doesn't |
| Very large PDF (hundreds of pages) | Upload waits for all extraction and chunking | Not measured yet; revisit with embeddings in Week 4 |
| Chunk settings changed after upload | Old documents keep their old chunks | Not handled: no re-ingest endpoint |
| A document uploaded before Week 3 | `status: uploaded`, 0 chunks | Not handled: delete and re-upload (the dev database had none) |
| Unexpected crash inside PyMuPDF | 500. Nothing is stored, because the transaction never opened. | Acceptable |

## 7. Tests
New or changed this week:

| Test | Proves |
|---|---|
| `test_upload_stores_metadata_and_file` | Now also `status: ready` and `chunk_count: 12` |
| `test_uploaded_chunks_can_be_inspected` | Chunks come back numbered 0-11, with the right page numbers and text; unknown document 404 |
| `test_scanned_pdf_is_stored_as_no_text` | 201, `no_text`, 2 pages, 0 chunks, empty chunk list |
| `test_chunk_settings_are_used` | `chunk_size=300, overlap=50` gives 35 chunks |
| `test_list_is_newest_first` | Now also checks `chunk_count` per document (8, 12) |
| `test_delete_removes_row_chunks_and_file` | After delete, 0 chunks left in the database |
| `test_clean_text_fixes_pdf_quirks` (4 cases) | Ligatures, non-breaking space, NUL, line-end hyphen vs normal hyphen, form feed/CRLF |
| `test_evidence_is_on_the_listed_pages` (19 cases) | Each evidence quote is in the PDF, on exactly the listed pages; unanswerable questions have no evidence |
| `test_ids_are_unique` | No duplicate question ids |

## 8. How to run it
```
docker compose up -d db                     # from the repo root
cd backend
uvicorn app.main:app --reload
curl -F file=@samples/01_clean_paper.pdf localhost:8000/documents
curl localhost:8000/documents/<id>/chunks

# Look at the tables directly:
docker compose exec db psql -U rag -d rag
  SELECT filename, status, page_count FROM documents;
  SELECT chunk_index, page_number, left(text, 60) FROM chunks ORDER BY document_id, chunk_index;
```

## 9. Interview questions

**What happens when a user uploads a PDF?**
The API checks the size and the PDF header, then reads each page's text with PyMuPDF and cleans it (Unicode normalisation, control characters, hyphenation, whitespace). It splits each page into overlapping, sentence-aware chunks of about 800 characters. In one transaction it stores the document row, all chunks with their page numbers, and the file. If anything fails, nothing is saved. It responds with the document, its status and its chunk count. The slow work happens before the transaction, so the transaction only holds quick writes.

**How do you store chunks, and why a separate table?**
A `chunks` table with a foreign key to `documents`, plus the page number and position. A separate table means one row per chunk, so each can get its own embedding in Week 4 and be searched individually. The foreign key with `ON DELETE CASCADE` means a chunk can never outlive its document.

**How do you handle document deletion?**
One `DELETE` on the document row. `ON DELETE CASCADE` removes its chunks in the same statement (and, from Week 4, their embeddings, which live in the same rows). After the commit, the PDF file is removed. The order guarantees we can at worst leave an unused file, never a database row pointing to nothing. A test checks that 0 chunks remain.

**Why clean the text? Give a concrete example.**
PostgreSQL can't store the NUL character in a text column, and PDFs sometimes contain it, so one bad character would make the whole upload fail. Ligatures like `ﬁ` would stop "find" from matching. Words hyphenated at line ends would be split in two. On my sample PDFs cleaning changed nothing, so I tested it with made-up strings. I'd rather say that than claim it improved results.

**How do you handle scanned PDFs?**
Extraction returns no text, so there are no chunks. I still store the document, with `status: no_text`, so the app can show it and explain why it can't be searched. OCR would be the next step, and it's out of scope.

**How did you build your evaluation set?**
From facts in the fictional sample PDFs, so the LLM can't answer from memory. Each question has exact evidence quotes and pages, and a test checks the quotes really are on those pages. Writing it against the real PDF text, not my notes, exposed a wrong page number in those notes. It includes unanswerable questions, to test "not in the document", and a document that contradicts itself. Retrieval will be scored automatically: did a top-K chunk contain the evidence?

**Why ingest during the upload instead of in the background?**
It's simple and takes under 100 ms for these PDFs. The cost is that big PDFs, and especially embeddings in Week 4, will make the upload request slow. The next step would be `status: processing` plus a background worker, and I'll decide that from measured times, not guesses.

## 10. Check yourself
1. Why does the upload create the UUID in Python instead of letting Postgres generate it?
2. What would a plain `JOIN` instead of `LEFT JOIN` do to `GET /documents`?
3. Why did the test fixture need `TRUNCATE documents CASCADE` this week?
4. If writing the PDF to disk fails, what happens to the chunks that were already inserted?
5. Why do q02 and q19 list two pages each?
6. When could NFKC normalisation change a document's meaning?

## 11. Carried to Week 4
- Check that `sentence-transformers`/`torch` install on Python 3.14 **first**. Fallback: a Python 3.12 venv via `uv`.
- Pick an embedding model; check its maximum input length against 800-character chunks.
- Add an `embedding vector(<dim>)` column to `chunks`, plus a vector index (HNSW).
- `POST /search` (or similar): question -> top-K chunks with page numbers, no LLM yet.
- Measure upload time with embeddings, and decide whether ingestion moves to the background.
- First Recall@K numbers from `questions.json`.
