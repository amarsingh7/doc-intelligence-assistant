"""Measure the running API: upload time, search latency, and Recall@3 through pgvector.

Uploads the sample PDFs, sends every question in eval/questions.json to /search
several times (within its own document, like the app's chat), optionally asks a
few through /ask, then deletes what it uploaded. Times are measured by this client,
so they include HTTP and JSON, like the app sees them.

Usage, from backend/ (the backend must be running; /ask also needs Ollama):
    python eval/measure_latency.py
    python eval/measure_latency.py --ask 5
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import httpx2 as httpx

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))  # find eval.answer_checks when run as a script

from eval.answer_checks import evidence_found  # noqa: E402
SAMPLES = ["01_clean_paper.pdf", "02_two_column_table.pdf", "03_scanned_contract.pdf", "04_employee_handbook.pdf"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    # 127.0.0.1, not localhost: on Windows "localhost" tries IPv6 first and adds ~2 s (Week 4).
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--repeat", type=int, default=5, help="searches per question")
    parser.add_argument("--ask", type=int, default=0, help="also time this many real /ask calls")
    args = parser.parse_args()

    questions = json.loads((BACKEND / "eval" / "questions.json").read_text(encoding="utf-8"))
    client = httpx.Client(base_url=args.url, timeout=300)
    ids: dict[str, str] = {}
    try:
        print("Upload (extract, chunk, embed, store):")
        for name in SAMPLES:
            started = time.perf_counter()
            response = client.post("/documents", files={"file": (name, (BACKEND / "samples" / name).read_bytes(),
                                                                  "application/pdf")})
            ms = (time.perf_counter() - started) * 1000
            response.raise_for_status()
            doc = response.json()
            ids[name] = doc["id"]
            print(f"  {name}: {ms:.0f} ms ({doc['page_count']} pages, {doc['chunk_count']} chunks, {doc['status']})")

        client.post("/search", json={"question": "warm-up", "top_k": 3}).raise_for_status()
        search_ms, hits, answerable = [], 0, 0
        for q in questions:
            body = {"question": q["question"], "document_id": ids[q["document"]], "top_k": 3}
            for _ in range(args.repeat):
                started = time.perf_counter()
                response = client.post("/search", json=body)
                search_ms.append((time.perf_counter() - started) * 1000)
                response.raise_for_status()
            if q["evidence"]:
                answerable += 1
                hits += evidence_found(q, [r["text"] for r in response.json()["results"]])
        print(f"\n/search, top 3, {len(questions)} questions x {args.repeat}: {_spread(search_ms, 'ms')}")
        print(f"Recall@3 through the API (pgvector, within each document): {hits}/{answerable} = {hits / answerable:.2f}")

        if args.ask:
            ask_s = []
            for q in [q for q in questions if q["evidence"]][: args.ask]:
                started = time.perf_counter()
                response = client.post("/ask", json={"question": q["question"], "document_id": ids[q["document"]]})
                ask_s.append(time.perf_counter() - started)
                response.raise_for_status()
                print(f"  /ask {q['id']}: {ask_s[-1]:.1f} s  {response.json()['answer'][:80]!r}")
            print(f"/ask, {len(ask_s)} questions: {_spread(ask_s, 's')}")
    finally:
        for doc_id in ids.values():
            client.delete(f"/documents/{doc_id}")


def _spread(values: list[float], unit: str) -> str:
    p95 = statistics.quantiles(values, n=20, method="inclusive")[18] if len(values) > 1 else values[0]
    return (f"median {statistics.median(values):.1f} {unit}, p95 {p95:.1f} {unit}, "
            f"max {max(values):.1f} {unit}")


if __name__ == "__main__":
    main()
