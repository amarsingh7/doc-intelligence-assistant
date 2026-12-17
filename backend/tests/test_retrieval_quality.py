"""A regression alarm for search quality, not a unit test of one function.

If a change to text cleaning, chunking or the embedding model makes retrieval
worse on the evaluation set, this fails. Same method as eval/evaluate_retrieval.py
(search within the question's own PDF, top 3), without the database."""
import json
from pathlib import Path

import numpy as np

from chunker import chunk_pages
from eval.answer_checks import evidence_found
from extract import extract_pages

BACKEND = Path(__file__).parent.parent
QUESTIONS = json.loads((BACKEND / "eval" / "questions.json").read_text(encoding="utf-8"))

MEASURED_HITS = 42  # of 42 answerable. Was 41 until tables became rows with headers (q26).


def test_recall_at_3_does_not_drop(embedder):
    chunks = []
    for name in sorted({q["document"] for q in QUESTIONS}):
        chunks += chunk_pages(extract_pages(BACKEND / "samples" / name), name, 800, 100)
    vectors = embedder.embed([c.text for c in chunks])

    misses = []
    answerable = [q for q in QUESTIONS if q["evidence"]]
    for q in answerable:
        ids = [i for i, c in enumerate(chunks) if c.doc_id == q["document"]]
        scores = vectors[ids] @ embedder.embed([q["question"]])[0]
        top = [chunks[ids[i]].text for i in np.argsort(-scores)[:3]]
        if not evidence_found(q, top):
            misses.append(q["id"])

    assert len(answerable) - len(misses) >= MEASURED_HITS, f"retrieval got worse; missed {misses}"
