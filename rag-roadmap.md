# RAG Document Intelligence Assistant: 8-Week Roadmap
 
Time budget: 10-12 hrs/week. Basic Python. Goal: a project I can explain end to end in interviews.
 
## Stack
| Layer | Choice |
|---|---|
| Mobile client | Flutter + Bloc |
| Backend | Python + FastAPI |
| Database | PostgreSQL + pgvector (run in Docker from Week 2) |
| PDF parsing | PyMuPDF |
| Embeddings | Sentence Transformers |
| LLM | Hosted LLM API behind a small `generate(prompt) -> str` interface |
| Testing | Pytest + Flutter tests |
 
## Architecture
Flutter app (upload, ask, view answers) -> FastAPI (document APIs, chat APIs)
- Ingestion pipeline: PDF -> text -> chunks -> embeddings
- Retrieval pipeline: question -> search -> context -> LLM
- PostgreSQL + pgvector: metadata, chunks, embeddings, chat history
Ingestion is separate from question answering. Never re-parse or re-embed a PDF per question.
 
## Weekly plan
 
### Week 1: Python and PDF -> chunks
- Setup: Python 3.11+, venv (or uv), repo `document-intelligence-assistant` with `backend/`, `docs/`, `README.md`. Commit from day one.
- Python for experienced devs: type hints, dataclasses, pathlib, json, comprehensions, exceptions, argparse, async/await overview, pytest basics.
- `extract.py`: PDF path -> list of `{page_number, text}` using PyMuPDF. Test on a clean paper, a table/two-column PDF, and a scanned PDF (detect empty text and log it).
- `chunker.py`: `chunk_text(text, chunk_size, overlap)`; each chunk keeps `doc_id`, `page_number`, `chunk_index`, `text`. Start character-based, then avoid cutting mid-sentence. Chunks stay within a page (simple citations).
- CLI: `python ingest.py sample.pdf --chunk-size 800 --overlap 100` writes `chunks.json`. 4-5 pytest tests (empty text, short text, overlap, metadata).
- Done when: CLI works on all 3 PDFs, JSON has all fields, tests pass, small commits.
- Explain: why overlap exists, scanned/table/multi-column problems, how chunk size affects retrieval.
### Week 2: FastAPI and PostgreSQL
- FastAPI routes, request/response models, validation, status codes, error handling, env config.
- PostgreSQL + pgvector in Docker. Basic SQL.
- Deliverable: API with document upload, list, delete; metadata in PostgreSQL.
### Week 3: Document ingestion
- PyMuPDF page-level extraction, text cleaning, configurable chunk size/overlap, metadata (doc ID, page).
- Deliverable: upload a PDF and inspect stored chunks and metadata.
- Start the evaluation question set now: jot down questions about test PDFs.
### Week 4: Embeddings and vector search
- Learn: what embeddings are, cosine similarity, semantic vs keyword search, how pgvector stores/queries.
- Implement embedding generation, storage, top-K retrieval.
- Deliverable: ask a question, get the most relevant passages with no LLM yet.
### Week 5: RAG and LLM integration
- Flow: question -> retrieve chunks -> build prompt with context -> LLM -> answer with source references.
- Learn prompt construction, context limits, hallucinations, grounding. Handle "answer not in document".
- Deliverable: backend returning grounded answers with page citations.
### Week 6: Flutter integration
- PDF upload screen, document list/details, chat screen, answer + citation display, loading/empty/error states, chat history.
- Bloc for state, connected to FastAPI.
- Deliverable: usable Flutter app on the RAG backend.
### Week 7: Evaluation and reliability
- Dataset of 30-50 questions with expected relevant passages.
- Measure Recall@K, Precision@K, answer faithfulness (manual or defined process), latency, behaviour when the answer is absent.
- Tests for ingestion, retrieval, API validation, failure handling.
- Deliverable: evaluation report with real numbers.
### Week 8: Polish and deployment
- Dockerise backend + DB, logging, config management, error handling, document deletion with chunk cleanup.
- README, architecture diagram, short demo video.
- Deliverable: deployable, documented project.
## Weekly time split (10-12 hrs)
Learning 2, implementing 6, testing/debugging 2, notes/GitHub/docs 1, buffer 1. For every hour of learning, spend about two implementing.
 
## Interview questions I must answer from my own implementation
- What are embeddings?
- How does chunking affect retrieval?
- Why pgvector?
- What is cosine similarity?
- How do I reduce hallucinations?
- How do I measure retrieval quality?
- How do I handle document deletion?
## Out of scope
Multiple LLM providers (beyond the one interface), custom embedding models, fine-tuning, Kubernetes, microservices, payments, multi-user collaboration. Voice is an optional extension after Week 8.
 
## Rules
1. No resume bullets until built and measured; keep notes of what I built and measured.
2. Use AI as a coding assistant, not a substitute for understanding.
3. Commit regularly with meaningful messages.
4. Be able to explain failure cases of anything AI helped generate.
5. Consistency over 8 weeks beats burnout; protect job performance.