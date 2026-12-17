# Week 1: PDF -> pages -> chunks

**Status:** done 2026-12-16, 14 tests passing, committed on branch `week-1-pdf-to-chunks` (3 commits).
**Who wrote what:** `extract.py` by hand (Dec 6), PDF-header check added with Claude (Dec 16). `chunker.py`, `ingest.py`, the tests, `pytest.ini` and `requirements.txt` written with Claude (Dec 16).
- [ ] I have read `chunker.py` line by line and can explain every function.

## 1. Goal
This is the first half of the **ingestion pipeline**: turn a PDF into small, labelled pieces of text ("chunks") that can later be embedded and searched.

```
Ingestion (once per PDF):   PDF -> text -> chunks -> embeddings -> database
                            [-- Week 1 --]   [Week 3]  [Week 4]   [Weeks 2-3]
Answering (per question):   question -> search chunks -> prompt -> LLM -> answer
```

Ingestion and answering are separate on purpose: a PDF is parsed and chunked once, never again per question.

## 2. What's in the repo

| File | Job | Main function |
|---|---|---|
| [backend/extract.py](../../backend/extract.py) | PDF -> text of each page; skips and logs empty pages | [`extract_pages(pdf_path) -> list[PageText]`](../../backend/extract.py#L15) |
| [backend/chunker.py](../../backend/chunker.py) | Page text -> overlapping chunks, each tagged with document, page and position | [`chunk_pages(pages, doc_id, chunk_size, overlap) -> list[Chunk]`](../../backend/chunker.py#L46), [`chunk_text(text, chunk_size, overlap) -> list[str]`](../../backend/chunker.py#L58) |
| [backend/ingest.py](../../backend/ingest.py) | Command line: runs both steps and writes `chunks.json` | [`ingest(pdf_path, chunk_size, overlap) -> dict`](../../backend/ingest.py#L17) |
| [backend/tests/test_extract.py](../../backend/tests/test_extract.py) | 4 tests on the real sample PDFs | |
| [backend/tests/test_chunker.py](../../backend/tests/test_chunker.py) | 10 tests (8 functions, one runs 3 cases) on chunking rules | |
| [backend/pytest.ini](../../backend/pytest.ini) | Lets `pytest` find the modules when run from `backend/` | |
| [backend/requirements.txt](../../backend/requirements.txt) | `pymupdf==2.1`, `pytest==9.2.0` | |
| [backend/samples/](../../backend/samples/README.md) | 3 fictional test PDFs + the facts each contains | |

## 3. How it works

```
samples/01_clean_paper.pdf
  |  extract_pages()                                     extract.py
  v
list[PageText]   PageText(page_number=1, text="Urban Beekeeping and Pollination Yield...\n...")
  |  chunk_pages(pages, doc_id, chunk_size=800, overlap=100)   chunker.py
  v
list[Chunk]      Chunk(doc_id="01_clean_paper", page_number=1, chunk_index=0, text="Urban Beekeeping...")
  |  ingest() + json.dumps                               ingest.py
  v
chunks.json
```

`chunks.json` looks like this (text shortened):
```json
{
  "doc_id": "01_clean_paper",
  "source": "samples\\01_clean_paper.pdf",
  "chunk_size": 800,
  "overlap": 100,
  "pages_with_text": 4,
  "chunks": [
    {"doc_id": "01_clean_paper", "page_number": 1, "chunk_index": 0, "text": "Urban Beekeeping and Pollination Yield ... increased vegetable yield by 23 percent compared with control plots."},
    {"doc_id": "01_clean_paper", "page_number": 1, "chunk_index": 1, "text": "metres of community gardens increased vegetable yield by 23 percent compared with control plots. Honey output ..."}
  ]
}
```

### Step 1: extract ([extract.py](../../backend/extract.py))
1. Missing file -> `FileNotFoundError`.
2. File doesn't start with `%PDF-` -> `ValueError`. Every real PDF starts with those 5 bytes.
3. `pymupdf.open()` fails (corrupted PDF) -> `ValueError`, keeping the original error as the cause.
4. For each page, `page.get_text()`. A page whose text is only whitespace is logged as a warning and skipped.
5. No pages at all -> one more warning. Returns an empty list instead of crashing.

### Step 2: chunk ([chunker.py](../../backend/chunker.py))
`chunk_pages` calls `chunk_text` once **per page**, so no chunk ever spans two pages. It numbers chunks across the whole document (`chunk_index` 0, 1, 2...).

`chunk_text` works like a sliding window:
1. **Flatten whitespace**: every run of spaces/newlines/tabs becomes one space. PDF line breaks come from layout, not meaning. (Week 3 turned this step into [`clean_text`](../../backend/chunker.py#L22), which also fixes ligatures, control characters and line-end hyphens.)
2. **Take a window** of `chunk_size` characters from `start`.
3. **Pull the end back to a clean boundary** ([`_find_end`](../../backend/chunker.py#L91)): the last sentence end (`. `, `! `, `? `) in the *second half* of the window. If there is none, the last space. If there is no space either (one giant "word"), cut hard.
4. **Choose where the next chunk starts** ([`_find_next_start`](../../backend/chunker.py#L104)): go back `overlap` characters from the end. Move forward to the first sentence start in that zone, or else the first word start.
5. Repeat until the end of the text.

Two guards keep the loop safe:
- Searching only the second half of the window means a chunk is never tiny just because a sentence happened to end near its start.
- `max(end - overlap, start + 1)` ([line 109](../../backend/chunker.py#L109)) means `start` always moves forward, so the loop always ends.

### Step 3: CLI ([ingest.py](../../backend/ingest.py))
`argparse` reads the PDF path, `--chunk-size` (default 800), `--overlap` (default 100) and `--out` (default `chunks.json`). A missing file, a non-PDF or bad sizes go through `parser.error()`: one-line message, exit code 2, no traceback. A scanned PDF still writes a file, with 0 chunks and a warning.

`ingest()` returns a dict instead of only writing a file, so Week 2/3's upload endpoint can call the same function.

## 4. Design decisions

| Decision | Why | Cost |
|---|---|---|
| Chunks stay inside one page | Each chunk cites exactly one page | Short leftover chunks at the end of a page. Page 1's last chunk is 216 chars and starts mid-sentence: "(Apis mellifera) are the most...". A sentence that crosses a page break is split. |
| Size counted in characters, not tokens | Simple; no tokenizer needed yet | Embedding models have a maximum input length in tokens and silently cut anything longer. Check in Week 4 that 800 chars fits the chosen model. |
| End chunks at sentence ends | A chunk cut mid-sentence holds half a thought, and its embedding is worse | The rule is naive: "Dr. Smith" or "e.g. this" look like sentence ends. |
| Overlap starts at a sentence start when possible | The repeated text is a whole sentence, not a fragment | If the last sentence is longer than `overlap`, the next chunk starts mid-sentence. Chunk 1 starts "metres of community gardens...". |
| Flatten all whitespace | Removes layout line breaks; puts table rows back on one line | Headings and paragraph breaks are lost: "Highlight 1 Sales grew across..." |
| Skip empty pages, don't raise | Scanned PDFs are expected input, not bugs | Page numbers can have gaps. That's why `PageText` stores `page_number` instead of relying on list position. |
| Check the `%PDF-` header | pymupdf opens .md/.txt/images without complaint. Forced with `filetype="pdf"`, it even opened `samples/README.md` as a 2-page PDF. | None worth mentioning |
| `doc_id` = file name without extension | No database yet | Two files with the same name collide. Replaced by a database id in Week 2. |
| `chunk_index` counts across the document | `(doc_id, chunk_index)` uniquely names a chunk | None |

## 5. What was measured
All runs used `--chunk-size 800 --overlap 100`.

| PDF | Pages with text | Characters per page (after flattening) | Chunks |
|---|---|---|---|
| 01_clean_paper | 4 of 4 | 2114, 1844, 1998, 902 | 12 |
| 02_two_column_table | 2 of 2 | 4434, 539 | 8 |
| 03_scanned_contract | 0 of 2 | 0, 0 | 0 (+ warnings) |

Effect of chunk size on `01_clean_paper`:

| chunk_size / overlap | Chunks | Average chars | Shortest | Longest |
|---|---|---|---|---|
| 300 / 50 | 35 | 235 | 122 | 282 |
| 800 / 100 | 12 | 624 | 178 | 790 |
| 1500 / 150 | 7 | 1022 | 409 | 1496 |

Cost of overlap (800 chars, overlap 100 vs 0): clean paper 11 -> 12 chunks and 6851 -> 7499 characters (+9.5%); two-column 7 -> 8 chunks (+8.6%).
Overlap in action: the "23 percent" fact on page 1 appears in both chunk 0 and chunk 1.
Not measured yet: whether a given chunk size gives *better retrieval*. That needs embeddings (Week 4) and the evaluation set (Week 7).

## 6. Failure cases

| Case | What happens | Handled? |
|---|---|---|
| Scanned PDF (image only) | `get_text()` returns nothing; each page is logged, 0 chunks | Detected and logged. No OCR (out of scope). |
| Tables | PyMuPDF puts every cell on its own line. After flattening: "Region Q2 Revenue Q3 Revenue Growth % Headcount North 420 498 18.6 34 ... East 210 268 27.6 17". Column names appear only once, so "East growth?" is answered by the sentence under the table, not the table itself. | Partly. A later fix is `page.find_tables()` or pymupdf4llm (already installed), which can output markdown tables. |
| Two-column page | Read column 1 then column 2, not interleaved | Fine on this sample only. Other layouts may interleave. |
| Page that is a scan plus a typed header | Passes the "empty page" check with just the header text | Not handled |
| Same header/footer on every page | Would be repeated in every page's chunks | Not in the samples; not handled |
| Not a PDF | `ValueError` -> CLI error, exit code 2 | Yes, tested |
| PDF header present but file corrupted | `ValueError` | Handled, but no test |

## 7. Tests
Run with `pytest` from `backend/`. 14 pass.

| Test | Proves |
|---|---|
| `test_clean_pdf_returns_every_page_in_order` | 4 pages, numbered 1-4, real text ("42" apiaries on page 1) |
| `test_scanned_pdf_returns_nothing_and_warns` | Scanned PDF -> `[]` plus a warning, no crash |
| `test_missing_file_raises` | Missing file -> `FileNotFoundError` |
| `test_non_pdf_raises_value_error` | A markdown file -> `ValueError` |
| `test_empty_text_gives_no_chunks` | Empty or whitespace-only text -> no chunks (no empty chunks emitted) |
| `test_short_text_is_one_chunk_with_whitespace_collapsed` | Short text -> exactly one chunk, whitespace flattened |
| `test_chunks_fit_size_and_do_not_cut_sentences` | No chunk exceeds `chunk_size`; each starts and ends on a sentence |
| `test_consecutive_chunks_overlap` | Each chunk's first sentence is also in the previous chunk |
| `test_zero_overlap_loses_and_repeats_nothing` | With overlap 0, the chunks joined together equal the original text exactly |
| `test_text_without_spaces_is_hard_split` | 2500 chars with no spaces -> chunks of 800, 800, 800, 400 (no infinite loop) |
| `test_bad_sizes_are_rejected` (3 cases) | `chunk_size=0`, `overlap == chunk_size` and `overlap < 0` raise `ValueError` |
| `test_metadata_and_chunks_stay_within_a_page` | Correct `doc_id` and page numbers (even with a page gap); `chunk_index` is 0..n-1; no chunk mixes text from two pages |

## 8. How to run it
```
cd backend
.venv\Scripts\Activate.ps1          # Git Bash: source .venv/Scripts/activate
pip install -r requirements.txt
pytest
python ingest.py samples/01_clean_paper.pdf --chunk-size 800 --overlap 100
python extract.py samples/01_clean_paper.pdf        # prints "page_number char_count" per page
python extract.py samples/03_scanned_contract.pdf   # prints only the empty-page warnings
```

## 9. Interview questions

**Why do chunks overlap?**
A chunk boundary can fall in the middle of the passage that answers a question. With overlap, the text near each boundary is in both neighbouring chunks, so at least one of them holds it whole. In this repo, the "23 percent yield increase" sentence sits at the end of chunk 0 and the start of chunk 1. The cost here: overlap 100 vs 0 adds about 9-10% more text and one extra chunk per sample PDF (clean paper: 11 -> 12 chunks). That's more to embed and store, and search results can contain near-duplicate passages.

**How does chunk size affect retrieval?**
Small chunks match a question precisely, but each one carries little context, and there are more of them to embed and search. On the clean paper, 300 chars gave 35 chunks. Large chunks carry more context, but one embedding has to represent several topics, so it matches any single question less sharply, and each chunk costs more prompt space. 1500 chars gave 7 chunks. 800 is a middle default. Which size retrieves best on these PDFs is not measured yet (Weeks 4 and 7).

**What goes wrong with scanned PDFs?**
They contain images, not text, so text extraction returns nothing. The extractor detects empty pages, logs them, and returns no chunks rather than crashing or storing empty chunks. Reading them would need OCR, which is out of scope.

**What goes wrong with tables and multi-column layouts?**
PDFs store positioned text, not structure. In the sample table each cell came out on its own line, so row meaning was weak. Flattening whitespace restored rows like "East 210 268 27.6 17", but the column names appear only once. Two-column pages can come out interleaved. On the sample, PyMuPDF read the columns in the right order, but that isn't guaranteed for every layout.

**Why keep chunks inside a page?**
So every answer can cite one exact page. The trade-off is short leftover chunks at page ends (216 chars on page 1), and a sentence that crosses a page break gets split.

**Why not just cut every 800 characters?**
A blind cut splits words and sentences, which makes the chunks harder to embed and to read as citations. Cutting at sentence ends keeps each chunk a set of whole thoughts. The fallbacks (word boundary, then hard cut) still handle text that has no sentence ends.

**What happens with bad input?**
A missing file, a non-PDF, a corrupted PDF and invalid sizes all raise clear errors, and the CLI reports them in one line with exit code 2. pymupdf alone would happily open a markdown file, so the `%PDF-` header is checked first. In Week 2 these errors become HTTP 400 responses.

## 10. Check yourself
Answer without looking, then check the code.
1. What would go wrong without `start + 1` in `max(end - overlap, start + 1)`?
2. Why does `_find_end` only look in the second half of the window?
3. Why does `_find_next_start` search only up to `end - 1`?
4. Why does `PageText` store `page_number` instead of using the list position?
5. What does the zero-overlap test prove that the other tests don't?
6. Where would OCR plug in, and what would it change in `extract_pages`?

## 11. Carried to Week 2
- ~~Commit Week 1 in small commits.~~ Done.
- `doc_id` becomes a database id instead of the file name.
- The upload endpoint calls `ingest()`/`chunk_pages()` directly. `FileNotFoundError` and `ValueError` map to HTTP 400.
- Start the evaluation question list from [samples/README.md](../../backend/samples/README.md) facts.
