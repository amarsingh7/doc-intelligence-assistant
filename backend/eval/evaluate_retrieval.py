"""Measure retrieval quality on eval/questions.json. No LLM, no database.

For each answerable question: embed it, rank chunks by cosine similarity, and
count a hit if a top-K chunk contains one of the question's evidence quotes
(all of them, for questions marked needs_all_evidence).

Usage, from backend/:
    python eval/evaluate_retrieval.py
    python eval/evaluate_retrieval.py --model BAAI/bge-small-en-v1.5 --chunk-size 400 --overlap 50
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))  # find chunker/extract/embeddings when run as a script

from chunker import Chunk, chunk_pages  # noqa: E402
from embeddings import DEFAULT_MODEL, Embedder  # noqa: E402
from eval.answer_checks import evidence_found  # noqa: E402
from extract import extract_pages  # noqa: E402

KS = (1, 3, 5)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--chunk-size", type=int, default=800)
    parser.add_argument("--overlap", type=int, default=100)
    args = parser.parse_args()

    questions = json.loads((BACKEND / "eval" / "questions.json").read_text(encoding="utf-8"))
    embedder = Embedder(args.model)

    # Ingest every document the questions mention, like the API does.
    chunks: list[Chunk] = []
    for name in sorted({q["document"] for q in questions}):
        pages = extract_pages(BACKEND / "samples" / name)
        chunks += chunk_pages(pages, name, args.chunk_size, args.overlap)
    chunk_vectors = embedder.embed([c.text for c in chunks])

    answerable = [q for q in questions if q["evidence"]]
    print(f"model {args.model} | chunks {args.chunk_size}/{args.overlap}: {len(chunks)} chunks | "
          f"{len(answerable)} answerable + {len(questions) - len(answerable)} unanswerable questions\n")

    for scope in ("document", "all"):
        hits = {k: 0 for k in KS}
        precision = {k: [] for k in KS}
        reciprocal_ranks, misses, unreachable = [], [], []
        top_scores = {"answerable": [], "unanswerable": []}
        query_ms = []
        by_document: dict[str, list[bool]] = {}  # hit at K=3, per document

        for q in questions:
            # "document": search only the question's PDF (chat about one document).
            # "all": search every PDF (harder: more chunks compete).
            ids = [i for i, c in enumerate(chunks) if scope == "all" or c.doc_id == q["document"]]
            started = time.perf_counter()
            q_vec = embedder.embed([q["question"]])[0]
            query_ms.append((time.perf_counter() - started) * 1000)
            scores = chunk_vectors[ids] @ q_vec  # cosine similarity (vectors are unit length)
            ranked = [ids[i] for i in np.argsort(-scores)]
            top_scores["answerable" if q["evidence"] else "unanswerable"].append(float(scores.max()))
            if not q["evidence"]:
                continue

            relevant = {i for i, c in enumerate(chunks)
                        if c.doc_id == q["document"] and any(e in c.text for e in q["evidence"])}
            if not relevant:  # every quote got split across a chunk boundary
                unreachable.append(q["id"])
            rank = next((r for r, i in enumerate(ranked, start=1) if i in relevant), None)
            reciprocal_ranks.append(1 / rank if rank else 0.0)
            for k in KS:
                found = len(relevant & set(ranked[:k]))
                hit = evidence_found(q, [chunks[i].text for i in ranked[:k]])
                hits[k] += hit
                precision[k].append(found / k)
                if k == 3:
                    by_document.setdefault(q["document"], []).append(hit)
            if rank != 1:
                top = chunks[ranked[0]]
                misses.append(f"  {q['id']} (relevant at rank {rank}): {q['question']}\n"
                              f"      top-1 was p{top.page_number} of {top.doc_id}: {top.text[:90]!r}")

        n = len(answerable)
        print(f"Scope: {scope}")
        print("  " + " | ".join(f"Recall@{k} {hits[k] / n:.2f} ({hits[k]}/{n})" for k in KS))
        print("  " + " | ".join(f"Precision@{k} {statistics.mean(precision[k]):.2f}" for k in KS)
              + f" | MRR {statistics.mean(reciprocal_ranks):.2f}")
        print("  Recall@3 by document: " + ", ".join(
            f"{name} {sum(h)}/{len(h)}" for name, h in sorted(by_document.items())))
        print(f"  Top-1 similarity, answerable: {_spread(top_scores['answerable'])}; "
              f"unanswerable: {_spread(top_scores['unanswerable'])}")
        print(f"  Question embedding time: median {statistics.median(query_ms):.0f} ms")
        if unreachable:
            print(f"  Evidence split across chunks (can never hit): {unreachable}")
        print("  Not ranked first:" if misses else "  Every answerable question ranked a relevant chunk first.")
        for m in misses:
            print(m)
        print()


def _spread(values: list[float]) -> str:
    return f"min {min(values):.2f} / median {statistics.median(values):.2f} / max {max(values):.2f}"


if __name__ == "__main__":
    main()
