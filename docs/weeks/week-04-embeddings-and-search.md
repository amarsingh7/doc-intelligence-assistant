# Week 4: Embeddings and vector search

**Status:** code complete 2026-12-17 on branch `week-4-embeddings`, 65 tests passing against Docker Postgres, not committed yet.
**Who wrote what:** all Week 4 code was written with Claude (Dec 17), and the measurements were run together.
- [ ] I have read `embeddings.py`, `app/search.py` and `eval/evaluate_retrieval.py`, and can explain them.

## 1. Goal
Turn every chunk into an **embedding**, store it in Postgres with pgvector, and find the chunks closest in meaning to a question.
**Deliverable** (roadmap): ask a question, get the most relevant passages. No LLM yet; that's Week 5.

```
Upload:  chunks -> embedding model -> 384 numbers per chunk -> chunks.embedding (pgvector)
Search:  question -> embedding model -> 384 numbers -> "nearest chunks" query in Postgres -> top K passages + pages
```

## Concepts from zero

| Term | Meaning | In this project |
|---|---|---|
| **Embedding** | A list of numbers (a vector) that represents a text's meaning. A model trained on millions of sentence pairs places texts with similar meaning close together. | `all-MiniLM-L6-v2` turns any text into **384 numbers** |
| **Cosine similarity** | How closely two vectors point the same way: 1 = same direction, 0 = unrelated, -1 = opposite. Length is ignored, only direction counts. | `score` in search results. "How much honey does a hive make?" vs "Honey output averaged 14.2 kilograms per hive per season.": **0.82**; vs "Customer churn fell from 6.1 percent to 4.8 percent.": **0.00** |
| **Normalised vector** | Scaled to length 1. Then cosine similarity is simply the dot product (multiply matching numbers and add them up). | `Embedder.embed` returns unit-length vectors |
| **Semantic vs keyword search** | Keyword search matches words. Semantic search matches meaning: "How much honey does a hive make?" finds "Honey output averaged 14.2 kilograms per hive" with few shared words. | All search here is semantic. Its weakness is exact things such as numbers and codes (see failure cases). |
| **pgvector** | A Postgres extension that adds a `vector(n)` column type and distance operators: `<=>` cosine distance, `<->` straight-line (L2) distance, `<#>` negative dot product | `embedding vector(384)`, ordered by `embedding <=> question` |
| **Cosine distance** | `1 - cosine similarity`. Smaller = closer. `ORDER BY distance` gives the nearest first. | `score = 1 - (embedding <=> question)` |
| **Exact vs approximate search** | Exact: compare the question with every vector (always right, slower as data grows). Approximate (ANN): an index such as **HNSW** (a graph of neighbouring vectors) jumps to good candidates quickly but can occasionally miss one. | An HNSW index exists. The planner chooses per query; see section 3. |
| **Recall@K** | Share of questions where at least one of the top K results contains the answer | K = 1, 3, 5 on `eval/questions.json` |
| **Precision@K** | Share of the top K results that contain the answer, averaged over questions | Capped by how many chunks contain the answer at all |
| **MRR** (mean reciprocal rank) | Average of 1 / rank of the first relevant result (rank 1 -> 1.0, rank 2 -> 0.5) | One number for "how high is the first good hit" |

## 2. What's in the repo

| File | Change |
|---|---|
| [backend/embeddings.py](../../backend/embeddings.py) | **New.** [`Embedder`](../../backend/embeddings.py#L17): loads the model once; `embed(texts)` returns unit-length vectors |
| [backend/app/search.py](../../backend/app/search.py) | **New.** [`POST /search`](../../backend/app/search.py#L38) |
| [backend/app/schema.sql](../../backend/app/schema.sql) | `embedding vector(384)` column on `chunks` (added with `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`), plus an HNSW index |
| [backend/app/db.py](../../backend/app/db.py) | [`init_database`](../../backend/app/db.py#L12) runs the schema **and** checks the column size matches the model. The pool registers the pgvector type on each connection. |
| [backend/app/documents.py](../../backend/app/documents.py) | Upload embeds all chunks ([line 64](../../backend/app/documents.py#L64)) before the transaction, and stores each vector with its chunk |
| [backend/app/main.py](../../backend/app/main.py) | Loads the model at startup; `create_app(settings, embedder)` lets tests share one loaded model |
| [backend/app/config.py](../../backend/app/config.py) | `EMBEDDING_MODEL` setting |
| [backend/eval/evaluate_retrieval.py](../../backend/eval/evaluate_retrieval.py) | **New.** Recall@K, Precision@K and MRR on the question set, for any model and chunk size |
| [backend/tests/test_embeddings.py](../../backend/tests/test_embeddings.py), [test_search.py](../../backend/tests/test_search.py) | 2 + 10 new tests |
| [backend/requirements.txt](../../backend/requirements.txt) | `sentence-transformers==6.3.0`, `torch==2.15.0`, `pgvector==0.5.1` |

### The search API
`POST /search` with JSON `{"question": "...", "document_id": "<optional uuid>", "top_k": 5}`.
- `document_id` limits the search to one PDF; leave it out to search all of them.
- `top_k` is 1-20 (default 5).
- Errors: an empty or whitespace-only question, or `top_k` out of range -> 422; unknown `document_id` -> 404.

Real response (text shortened):
```json
{"question": "How many rooftop apiaries were studied?",
 "results": [{"document_id": "…", "filename": "01_clean_paper.pdf", "chunk_index": 0, "page_number": 1,
              "text": "Urban Beekeeping and Pollination Yield … We studied 42 rooftop apiaries …", "score": 0.42}, …]}
```

## 3. How it works

### Startup ([main.py](../../backend/app/main.py#L30))
1. Load the embedding model: 2.7 s. The very first start also downloads it (~90 MB) from Hugging Face into a local cache.
2. `init_database`: run `schema.sql`, then read the `embedding` column's size from Postgres's catalogue (`pg_attribute.atttypmod`). If the model's vector size differs, **refuse to start**: vectors of the wrong length can't be stored or compared.
3. Open the connection pool. Each new connection runs `register_vector`, so numpy arrays go in and out as pgvector values.

### Upload
Same as Week 3, plus one step before the transaction: `embed([chunk texts])` gives one 384-number vector per chunk, stored in the same `INSERT` as the chunk. Embedding is now **most of the upload time** (see measurements).

### Search ([search.py](../../backend/app/search.py#L38))
1. If `document_id` was given, check it exists (404 if not).
2. Embed the question (about 30 ms).
3. Run:
```sql
SELECT c.document_id, d.filename, c.chunk_index, c.page_number, c.text,
       1 - (c.embedding <=> %(question)s) AS score
FROM chunks c JOIN documents d ON d.id = c.document_id
WHERE c.embedding IS NOT NULL [AND c.document_id = %(document_id)s]
ORDER BY c.embedding <=> %(question)s
LIMIT %(top_k)s
```
Only fixed strings are added to the SQL text; the question vector, the document id and `top_k` are parameters.

**Which plan Postgres picked** (`EXPLAIN`): searching **all** documents used the HNSW index (`Index Scan using chunks_embedding_hnsw`). Searching **one** document scanned that document's rows and sorted them: an exact search.

### Evaluation script ([evaluate_retrieval.py](../../backend/eval/evaluate_retrieval.py))
It ingests the sample PDFs in memory with the same `extract -> chunk -> embed` code, embeds each question, and ranks chunks by cosine similarity using numpy (exact search, no database). A **hit** means a top-K chunk contains one of the question's evidence quotes from `questions.json`. Two scopes: within the question's document, and across all documents. It also lists every question whose best chunk wasn't ranked first, and flags evidence that got split across chunks. Options `--model`, `--chunk-size` and `--overlap` make comparisons a one-line change.

## 4. Design decisions

| Decision | Why | Cost |
|---|---|---|
| `all-MiniLM-L6-v2` | **Measured:** Recall@3 1.00 vs 0.88 for `bge-small-en-v1.5`; 24 ms vs 38 ms per question; both 384 dimensions | bge ranked more answers first (Recall@1 0.81 vs 0.75), but missed both table questions entirely |
| Keep 800-character chunks | **Measured:** best Recall@3 with no truncation. 1500 scored higher at rank 1, but half its chunks exceed the model's 256-token limit, and the test set is too small to trust that. | See section 5 |
| Model runs inside the API process | No extra service to deploy; one model shared by uploads and searches | Startup takes ~22 s (mostly importing PyTorch), and every `--reload` restart pays it. Embedding uses the server's CPU. |
| Unit-length vectors + cosine distance (`<=>`) | Standard for Sentence Transformers; scores are comparable across questions | None |
| `vector(384)` in the schema + startup check | Postgres needs a fixed size; a mismatch fails at startup, not on the first upload | Changing to a model with a different size means changing the column and re-embedding everything |
| HNSW index | Searches stay fast as the number of chunks grows | Approximate: can miss a result at scale (see failure cases) |
| Embed during the upload request | Simple; 0.5-0.7 s for the samples | A 300-page PDF would take a minute or more inside one request. Then: background ingestion with `status: processing`. |
| No similarity threshold for "not found" | **Measured:** answerable questions scored as low as 0.12, unanswerable ones as high as 0.50, so no cut-off separates them | Week 5 must handle "not in the document" in the LLM prompt |
| Evaluate in memory, then cross-check through the API | Fast and repeatable for comparing models and sizes; the API run uses the real pgvector path | Two code paths. The cross-check matched exactly (below). |

## 5. What was measured
All runs used the 16 answerable questions in `eval/questions.json`, searching within the question's document.

**Model comparison** (800/100 chunks, 20 chunks in total):

| Model | Recall@1 | Recall@3 | Recall@5 | Precision@5 | MRR | Per question |
|---|---|---|---|---|---|---|
| all-MiniLM-L6-v2 | 0.75 (12/16) | **1.00** (16/16) | **1.00** | 0.48 | 0.88 | 24 ms |
| bge-small-en-v1.5 | 0.81 (13/16) | 0.88 (14/16) | 0.88 | 0.45 | 0.86 | 38 ms |

- MiniLM's 4 misses at rank 1 were all found at rank 2 (q03, q06, q09, q15).
- bge's misses were the two **table** questions: q14 found at rank 6, q16 at rank 7. Its top hit for both was the page 1 prose.

**Chunk size** (MiniLM):

| chunk_size / overlap | Chunks | Recall@1 | Recall@3 | Precision@5 | MRR | Largest chunk (tokens) | Chunks over the 256-token limit |
|---|---|---|---|---|---|---|---|
| 300 / 50 | 56 | 0.62 | 0.88 | 0.46 | 0.76 | 86 | 0 |
| **800 / 100** | 20 | 0.75 | **1.00** | 0.48 | 0.88 | 157 | **0** |
| 1500 / 150 | 12 | 0.81 | 1.00 | 0.36 | 0.91 | 300 | **6 of 12** |

**Similarity of the best match** (MiniLM): answerable questions min 0.12 / median 0.60 / max 0.72; unanswerable min 0.07 / median 0.15 / max 0.50. The ranges overlap. (bge's scores bunch up even more: 0.54-0.84 vs 0.55-0.68.)

**Through the real API and pgvector:** Recall@1/3/5 = 0.75 / 1.00 / 1.00, exactly the same as the in-memory run.

**Speed:**
- Search round trip: median **40 ms**, 95th percentile 45 ms (19 questions). The server log splits it as roughly 30 ms embedding the question and 8 ms for the SQL query.
- Upload: clean paper 718 ms (598 ms of it embedding); two-column 474 ms (382 ms embedding). In Week 3, without embeddings, these were 89 and 74 ms.
- Server start until `/health` answers: 21.7 s (model load itself 2.7 s; the rest is importing PyTorch). Tests: 65 in ~18 s (2.4 s before PyTorch).

**A measuring mistake worth remembering:** the first latency run showed a **2.08 s** median. On this machine, Python resolves `localhost` to the IPv6 address `::1` first; uvicorn only listens on IPv4 `127.0.0.1`, so every request waited about 2 s before falling back. Using `127.0.0.1` gave the real 40 ms. The server log (36 ms) was what showed the client number was wrong.

**Embedding model install:** torch 2.15 and sentence-transformers 6.3 installed on Python 3.14 without problems (about 5 minutes), so the Python 3.12 fallback wasn't needed.

## 6. Failure cases

| Case | What happens | Handled? |
|---|---|---|
| Question the document can't answer | Search still returns the top K, with scores up to 0.50 | By design: search always returns something. Week 5's prompt must say "not in the document". |
| Exact-value questions (numbers, totals) | Ranked lower: q15 "total Q3 revenue" found its table chunk at rank 2 | OK with K >= 3. Hybrid search (adding keyword search) is a known improvement. |
| Chunk longer than the model's limit | The end of the chunk is silently ignored by the embedding | Avoided: at 800 characters the largest chunk is 157 of 256 tokens |
| Switching to another model **with the same size** (e.g. bge-small, also 384) | Startup check passes, but old vectors come from a different model, so search results are meaningless | **Not handled.** Would need the model name stored per document, or re-embedding on change. |
| Switching to a model with a different size | Server refuses to start, with an explanation | Yes, tested |
| Search within one document when there are many documents | With the HNSW index, Postgres fetches the ~40 nearest chunks overall and then filters, so it can return fewer than `top_k` | Not seen here: Postgres used an exact scan for one-document searches (EXPLAIN), and a 6-copy stress test returned all 5 results. Fix if it appears: `SET hnsw.iterative_scan = relaxed_order` (pgvector 0.8+). |
| Chunks stored before Week 4 | No embedding, so excluded from search | Re-upload (the dev database had none) |
| First start with no internet | The model can't download, so the server can't start | Not handled; afterwards the model is cached |
| Results look better than they would in real use | 2 short, topic-distinct PDFs, 20 chunks, and the synthetic PDFs repeat each paragraph 3 times | Known limitation: more and messier documents in Week 7 |

## 7. Tests
65 total. New this week:

| Test | Proves |
|---|---|
| `test_vectors_have_model_dimension_and_unit_length` | 384 numbers per text, length 1 (so dot product = cosine) |
| `test_similar_meaning_scores_higher_than_unrelated` | A honey question is closer to the honey sentence (0.82) than to a churn sentence (0.00) |
| `test_uploaded_chunks_have_embeddings` | All 12 chunks get a stored embedding |
| `test_search_finds_the_passage_with_the_answer` | "How many rooftop apiaries…" -> top result contains "We studied 42 rooftop apiaries", page 1; scores in descending order |
| `test_document_id_limits_the_search` | Without a filter the revenue question finds the sales report; with the bee paper's id, only bee-paper chunks come back |
| `test_search_with_no_documents_returns_nothing` | Empty results, not an error |
| `test_invalid_search_requests_are_422` (4 cases) | Whitespace-only question, `top_k` 0 or 21, missing question |
| `test_unknown_document_is_404` | Unknown `document_id` |
| `test_startup_fails_if_model_does_not_fit_the_column` | A 10-dimension model -> startup error mentioning `vector(384)` |

## 8. How to run it
```
docker compose up -d db                       # from the repo root
cd backend
pip install -r requirements.txt               # PyTorch is large: allow a few minutes
uvicorn app.main:app --reload                 # ~20 s to start
curl -F file=@samples/01_clean_paper.pdf http://127.0.0.1:8000/documents
curl -X POST http://127.0.0.1:8000/search -H "Content-Type: application/json" \
     -d '{"question": "How many rooftop apiaries were studied?", "top_k": 3}'

python eval/evaluate_retrieval.py                                    # default model, 800/100
python eval/evaluate_retrieval.py --model BAAI/bge-small-en-v1.5     # compare a model
python eval/evaluate_retrieval.py --chunk-size 300 --overlap 50      # compare a chunk size
```
Use `127.0.0.1`, not `localhost`, on this machine (see the measuring mistake above).

## 9. Interview questions

**What are embeddings?**
A model turns text into a fixed-length list of numbers, 384 in my case, so that texts with similar meaning end up close together. That lets me search by meaning: "How much honey does a hive make?" finds "Honey output averaged 14.2 kilograms per hive" even though the wording differs.

**What is cosine similarity, and why normalise?**
It measures whether two vectors point the same way, from 1 (same) through 0 (unrelated). I normalise every vector to length 1, so cosine similarity is just the dot product. pgvector's `<=>` gives cosine distance, which is 1 minus that, and I sort by it.

**Why pgvector instead of a dedicated vector database?**
My chunks, metadata and embeddings live in one Postgres. One query can join chunks to documents and filter by document. Deleting a document cascades to its embeddings in the same transaction. There's one system to run and back up. A dedicated vector database pays off at much larger scale than this.

**How does pgvector find the nearest chunks?**
Either exactly, by comparing with every vector and sorting, or approximately, with an HNSW index (a graph that jumps to near neighbours). The planner chooses per query: my one-document searches ran exactly, and all-document searches used the index. The approximate path has a known catch with filters: it filters after fetching about 40 candidates, so it can come back short. pgvector's iterative scan setting fixes that.

**How do you measure retrieval quality? What are your numbers?**
A question set with exact evidence quotes. A hit is a top-K chunk containing the quote. With MiniLM and 800-character chunks: Recall@1 0.75, Recall@3 1.00, MRR 0.88 over 16 questions. The same numbers came back through the real API and pgvector. The set is small and the documents are easy, so these are optimistic, and I say so.

**How did you choose the embedding model?**
I measured two candidates on my questions instead of picking by reputation. MiniLM found every answer in the top 3; bge-small missed both table questions entirely, and was 60% slower per query. bge was slightly better at rank 1, but the LLM gets the top 3-5 chunks, so Recall@3 matters more.

**How does chunk size affect retrieval? (now measured)**
Small chunks (300) scattered facts across 56 pieces: Recall@3 0.88. 800 reached 1.00. 1500 looked even better at rank 1, but half its chunks were over the model's 256-token limit, so their endings were invisible to search. With only 12 chunks, a top 5 is almost half the corpus. I kept 800: complete recall, no truncation, and smaller prompts.

**Can you detect "the answer isn't in the document" with a score threshold?**
Not with this model. I measured the best-match scores: answerable questions went as low as 0.12, unanswerable ones as high as 0.50. Any cut-off would either reject real answers or accept non-answers, so that decision moves to the LLM prompt in Week 5.

**What happens if you change the embedding model?**
If the vector size changes, the app refuses to start, because the column is `vector(384)`. If the size is the same, nothing stops it, and that's the dangerous case: old and new vectors are incomparable. The fix is to record the model per document and re-embed on change.

## 10. Check yourself
1. Why does normalising vectors make cosine similarity equal to the dot product?
2. What does `1 - (embedding <=> question)` return, and why sort by `<=>` rather than by `score`?
3. Why did 1500-character chunks look better at rank 1 than they really are?
4. Why did the first latency measurement say 2 seconds?
5. What does `init_database` check, and why is the same-size model swap still dangerous?
6. Why is Recall@3 a better target than Recall@1 for this project?

## 11. Carried to Week 5
- Pick a hosted LLM and add a small `generate(prompt) -> str` interface (roadmap).
- `POST /ask`: search top K (3-5) -> prompt with numbered passages and page numbers -> answer with citations.
- Handle "not in the document" in the prompt; test with q10, q11 and q18, and the contradiction q19.
- Grow the question set toward 30 (Week 7 target 30-50), including harder table and number questions.
- Later, if needed: background ingestion for big PDFs; store the model name per document.
