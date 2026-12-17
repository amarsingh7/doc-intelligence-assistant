"""POST /ask: find the passages closest to the question, have the LLM answer
from them only, and return the answer with the pages it cites."""
import logging
import time
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.search import find_chunks
from llm import LLMError
from rag import NOT_FOUND, Passage, build_prompt, cited_numbers, is_not_found

logger = logging.getLogger(__name__)
router = APIRouter(tags=["ask"])


class AskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=1000)
    document_id: UUID | None = None  # None = use every document
    # Default 3: measured as accurate as 5 (13/16 and 3/3 both) with a median
    # 22 s instead of 33 s on a laptop CPU, because reading the prompt is most
    # of the wait (docs/weeks/week-05-rag-answers.md).
    # At most 10: a chunk is at most ~200 tokens, so the prompt stays far
    # below the LLM's 4096-token window (see llm.py).
    top_k: int = Field(default=3, ge=1, le=10)


class Citation(BaseModel):
    number: int  # the [n] used in the answer
    document_id: UUID
    filename: str
    page_number: int
    chunk_index: int
    text: str
    score: float


class AskResponse(BaseModel):
    question: str
    answer: str
    found: bool  # False: the passages don't contain the answer
    citations: list[Citation]


@router.post("/ask", response_model=AskResponse)
def ask(body: AskRequest, request: Request):
    started = time.perf_counter()
    # Borrow a database connection for retrieval only. Generating can take 30+ s
    # on a CPU, and the pool has 4 connections: holding one during generation
    # would let 4 slow questions block every upload and search.
    with request.app.state.pool.connection() as conn:
        chunks = find_chunks(
            conn, request.app.state.embedder, body.question, body.document_id, body.top_k
        )
    if not chunks:  # nothing uploaded, or no text: don't ask the LLM to answer from nothing
        return {"question": body.question, "answer": NOT_FOUND, "found": False, "citations": []}

    prompt = build_prompt(
        body.question, [Passage(c["filename"], c["page_number"], c["text"]) for c in chunks]
    )
    retrieved = time.perf_counter()
    try:
        answer = request.app.state.llm.generate(prompt)
    except LLMError as e:
        logger.error("LLM failed: %s", e)
        raise HTTPException(503, str(e)) from e

    found = not is_not_found(answer)
    numbers = cited_numbers(answer, len(chunks)) if found else []
    logger.info(
        "Ask: retrieve %.0f ms, generate %.1f s, cited %s, answer %r",
        (retrieved - started) * 1000, time.perf_counter() - retrieved, numbers, answer[:200],
    )
    if found and not numbers:
        logger.warning("Answer cites no passage, so nothing backs it up.")
    return {
        "question": body.question,
        # One fixed sentence for "not found", even if the model added words around it.
        "answer": answer if found else NOT_FOUND,
        "found": found,
        "citations": [{"number": n, **chunks[n - 1]} for n in numbers],
    }
