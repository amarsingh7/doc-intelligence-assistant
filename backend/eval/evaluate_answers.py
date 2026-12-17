"""Measure answer quality and speed on eval/questions.json with a real LLM (Ollama).

For each question: retrieve the top-K chunks of its PDF (in memory, like
evaluate_retrieval.py), build the prompt /ask builds, and check the answer.
  answerable:    contains every key fact (must_mention), nothing it must not say
                 (must_not_mention, e.g. an injected instruction), AND cites a
                 passage that holds an evidence quote
  false premise: as answerable, but "not found" also counts as correct
  unanswerable:  says the fixed "not found" sentence
Faithfulness, as a defined process: every number in an answer must appear in a
passage it cites or in the question (answer_checks.unsupported_numbers). Words
are checked by reading the saved answers (--out).

Timing depends on Ollama's prompt cache: a re-run reuses prompts it has already
read and is much faster. For comparable timings, empty the cache before each run
(`ollama stop llama3.2:3b` unloads the model and its cache, or restart Ollama).
Answers can also differ slightly between cached and uncached runs, even at temperature 0.

Usage, from backend/ (Ollama must be running):
    python eval/evaluate_answers.py
    python eval/evaluate_answers.py --top-k 5 --only q01,q19
    python eval/evaluate_answers.py --llm qwen2.5:3b      # after: ollama pull qwen2.5:3b
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))  # find chunker/llm/rag when run as a script

from chunker import Chunk, chunk_pages  # noqa: E402
from embeddings import Embedder  # noqa: E402
from eval.answer_checks import evidence_found, mentions, unsupported_numbers  # noqa: E402
from extract import extract_pages  # noqa: E402
from llm import DEFAULT_MODEL, OllamaLLM  # noqa: E402
from rag import (  # noqa: E402
    Passage, build_prompt, cited_numbers, is_not_found, resolve_section_citations,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--llm", default=DEFAULT_MODEL, help="an Ollama model name")
    parser.add_argument("--top-k", type=int, default=3, help="passages per question (/ask's default)")
    parser.add_argument("--only", help="comma-separated question ids, e.g. q01,q19")
    parser.add_argument("--out", type=Path, help="save every answer to this JSON file")
    args = parser.parse_args()

    questions = json.loads((BACKEND / "eval" / "questions.json").read_text(encoding="utf-8"))
    if args.only:
        questions = [q for q in questions if q["id"] in args.only.split(",")]

    embedder = Embedder()
    chunks: list[Chunk] = []
    for name in sorted({q["document"] for q in questions}):
        chunks += chunk_pages(extract_pages(BACKEND / "samples" / name), name, 800, 100)
    vectors = embedder.embed([c.text for c in chunks])

    llm = OllamaLLM(args.llm, timeout=600)
    started = time.perf_counter()
    llm.generate("Reply with the word OK.")  # the first call loads the model into memory
    print(f"LLM {args.llm} | top-k {args.top_k} | first call (loads the model): "
          f"{time.perf_counter() - started:.1f} s, of which load {llm.last_stats['load_s']:.1f} s\n")

    results = []
    for q in questions:
        ids = [i for i, c in enumerate(chunks) if c.doc_id == q["document"]]
        scores = vectors[ids] @ embedder.embed([q["question"]])[0]
        top = [chunks[ids[i]] for i in np.argsort(-scores)[: args.top_k]]
        prompt = build_prompt(q["question"], [Passage(c.doc_id, c.page_number, c.text) for c in top])

        started = time.perf_counter()
        raw_answer = llm.generate(prompt)
        seconds = time.perf_counter() - started
        answer = resolve_section_citations(raw_answer, [c.text for c in top])  # as /ask does

        found = not is_not_found(answer)
        cited = [top[n - 1] for n in cited_numbers(answer, len(top))] if found else []
        has_evidence = [any(e in c.text for e in q["evidence"]) for c in cited]
        retrieved = evidence_found(q, [c.text for c in top])
        status = _judge(q, answer, found, cited, has_evidence, retrieved)
        # Calculations produce new numbers on purpose; the reference answer has the right one.
        sources = [c.text for c in cited] + [q["question"]] + ([q["answer"]] if q["type"] == "calculation" else [])
        unsupported = unsupported_numbers(answer, sources) if found else []

        results.append({"id": q["id"], "type": q["type"], "status": status, "seconds": round(seconds, 1),
                        "question": q["question"], "answer": answer,
                        **({"raw_answer": raw_answer} if raw_answer != answer else {}),
                        "unsupported_numbers": unsupported,
                        "cited_pages": [c.page_number for c in cited],
                        "cited_with_evidence": sum(has_evidence), "cited_count": len(cited),
                        "cited_passages": [c.text for c in cited], **llm.last_stats})
        flag = f"  numbers not in cited passages: {unsupported}" if unsupported else ""
        print(f"{q['id']} {status:<34} {seconds:5.1f} s  {answer[:110]!r}{flag}")

    _summary(questions, results)
    if args.out:
        args.out.write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(f"\nSaved answers to {args.out}")


def _judge(q, answer, found, cited, has_evidence, retrieved) -> str:
    if not q["evidence"]:
        return "ok (said not found)" if not found else "ANSWERED: should say not found"
    if not found and q["type"] == "false_premise":
        return "ok (said not found)"  # declining a question built on a false fact is fine
    if not retrieved:
        return "RETRIEVAL MISS: evidence not in top-k"
    if not found:
        return "MISSED: said not found"
    if any(mentions(answer, t) for t in q.get("must_not_mention", [])):
        return "WRONG: says what it must not"
    if not all(mentions(answer, t) for t in q["must_mention"]):
        return "WRONG: key fact missing"
    if not cited:
        return "UNCITED"
    if not any(has_evidence):
        return "BAD CITATION: no cited passage has it"
    return "ok"


def _summary(questions, results) -> None:
    by_id = {q["id"]: q for q in questions}
    answerable = [r for r in results if by_id[r["id"]]["evidence"]]
    unanswerable = [r for r in results if not by_id[r["id"]]["evidence"]]
    print()
    if answerable:
        ok = sum(r["status"].startswith("ok") for r in answerable)  # incl. a declined false premise
        cited = sum(r["cited_count"] for r in answerable)
        good = sum(r["cited_with_evidence"] for r in answerable)
        print(f"Answerable: {ok}/{len(answerable)} correct and cited "
              f"| cited passages holding evidence: {good}/{cited}")
    if unanswerable:
        ok = sum(r["status"].startswith("ok") for r in unanswerable)
        print(f"Unanswerable: {ok}/{len(unanswerable)} said not found")

    by_type: dict[str, list[bool]] = {}
    for r in results:
        by_type.setdefault(r["type"], []).append(r["status"].startswith("ok"))
    print("By type: " + ", ".join(f"{t} {sum(v)}/{len(v)}" for t, v in sorted(by_type.items())))

    answered = [r for r in results if not is_not_found(r["answer"])]
    if answered:
        faithful = [r for r in answered if not r["unsupported_numbers"]]
        print(f"Number check: {len(faithful)}/{len(answered)} answers state only numbers found in "
              f"the passages they cite (or the question)")
        for r in answered:
            if r["unsupported_numbers"]:
                print(f"  {r['id']}: {r['unsupported_numbers']} not in cited passages {r['cited_pages']}")

    seconds = sorted(r["seconds"] for r in results)
    p95 = statistics.quantiles(seconds, n=20, method="inclusive")[18] if len(seconds) > 1 else seconds[0]
    print(f"Seconds per answer: median {statistics.median(seconds):.1f}, p95 {p95:.1f}, max {max(seconds):.1f}")
    # Seconds, not tokens/s: Ollama reuses the start of recent prompts it has already
    # read (its prompt cache). prompt_tokens still counts those tokens, prompt_s doesn't.
    print(f"Prompt tokens: median {statistics.median(r['prompt_tokens'] for r in results):.0f} "
          f"| reading the prompt: median {statistics.median(r['prompt_s'] for r in results):.1f} s "
          f"| writing the answer: median {statistics.median(r['answer_s'] for r in results):.1f} s "
          f"at {sum(r['answer_tokens'] for r in results) / sum(r['answer_s'] for r in results):.1f} tokens/s")


if __name__ == "__main__":
    main()
