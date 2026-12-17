"""POST /ask: find the passages closest to the question, have the LLM answer
from them only, save the exchange, and return the answer with the pages it cites.
GET /documents/{id}/messages: a document's chat history."""
import logging
import time
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg import Connection
from psycopg.errors import ForeignKeyViolation
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, ConfigDict, Field

from app.db import get_conn
from app.search import find_chunks
from llm import LLMError
from rag import (
    NOT_FOUND, Passage, build_prompt, cited_numbers, is_not_found, resolve_section_citations,
)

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


class MessageOut(BaseModel):
    """One question and its answer, as returned by /ask and stored in the chat history."""

    id: UUID
    document_id: UUID | None
    question: str
    answer: str
    found: bool  # False: the passages don't contain the answer
    citations: list[Citation]
    created_at: datetime


@router.post("/ask", response_model=MessageOut)
def ask(body: AskRequest, request: Request):
    started = time.perf_counter()
    pool: ConnectionPool = request.app.state.pool
    # Borrow a database connection for retrieval only. Generating can take 30+ s
    # on a CPU, and the pool has 4 connections: holding one during generation
    # would let 4 slow questions block every upload and search.
    with pool.connection() as conn:
        chunks = find_chunks(
            conn, request.app.state.embedder, body.question, body.document_id, body.top_k
        )

    if not chunks:  # nothing uploaded, or no text: don't ask the LLM to answer from nothing
        return _save(pool, body, NOT_FOUND, False, [])

    prompt = build_prompt(
        body.question, [Passage(c["filename"], c["page_number"], c["text"]) for c in chunks]
    )
    retrieved = time.perf_counter()
    try:
        answer = request.app.state.llm.generate(prompt)
    except LLMError as e:
        logger.error("LLM failed: %s", e)
        raise HTTPException(503, str(e)) from e

    answer = resolve_section_citations(answer, [c["text"] for c in chunks])  # [4.3] -> [1]
    found = not is_not_found(answer)
    numbers = cited_numbers(answer, len(chunks)) if found else []
    logger.info(
        "Ask: retrieve %.0f ms, generate %.1f s, cited %s, answer %r",
        (retrieved - started) * 1000, time.perf_counter() - retrieved, numbers, answer[:200],
    )
    if found and not numbers:
        logger.warning("Answer cites no passage, so nothing backs it up.")
    citations = [Citation(number=n, **chunks[n - 1]) for n in numbers]
    # One fixed sentence for "not found", even if the model added words around it.
    return _save(pool, body, answer if found else NOT_FOUND, found, citations)


@router.get("/documents/{document_id}/messages", response_model=list[MessageOut])
def list_messages(document_id: UUID, conn: Connection = Depends(get_conn)):
    """The document's questions and answers, oldest first (chat order)."""
    if conn.execute("SELECT 1 FROM documents WHERE id = %s", (document_id,)).fetchone() is None:
        raise HTTPException(404, "Document not found.")
    return conn.execute(
        "SELECT * FROM messages WHERE document_id = %s ORDER BY created_at", (document_id,)
    ).fetchall()


def _save(
    pool: ConnectionPool, body: AskRequest, answer: str, found: bool, citations: list[Citation]
) -> dict:
    """Store the exchange in the chat history. Runs after generation, so a failed
    or timed-out LLM call leaves nothing half-saved."""
    try:
        with pool.connection() as conn, conn.transaction():
            return conn.execute(
                "INSERT INTO messages (document_id, question, answer, found, citations)"
                " VALUES (%s, %s, %s, %s, %s) RETURNING *",
                (body.document_id, body.question, answer, found,
                 Jsonb([c.model_dump(mode="json") for c in citations])),  # UUIDs -> strings
            ).fetchone()
    except ForeignKeyViolation:
        # The document was deleted while the LLM was writing the answer.
        raise HTTPException(404, "Document not found.") from None
