"""Semantic search: a question in, the most similar chunks out. No LLM here;
app/ask.py passes these chunks to one."""
import logging
import time
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg import Connection
from pydantic import BaseModel, ConfigDict, Field

from app.db import get_conn
from embeddings import Embedder

logger = logging.getLogger(__name__)
router = APIRouter(tags=["search"])


class SearchRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " becomes "" and fails min_length

    question: str = Field(min_length=1, max_length=1000)
    document_id: UUID | None = None  # None = search every document
    top_k: int = Field(default=5, ge=1, le=20)


class SearchResult(BaseModel):
    document_id: UUID
    filename: str
    chunk_index: int
    page_number: int
    text: str
    score: float  # cosine similarity: higher = closer in meaning (max 1)


class SearchResponse(BaseModel):
    question: str
    results: list[SearchResult]


@router.post("/search", response_model=SearchResponse)
def search(body: SearchRequest, request: Request, conn: Connection = Depends(get_conn)):
    rows = find_chunks(conn, request.app.state.embedder, body.question, body.document_id, body.top_k)
    return {"question": body.question, "results": rows}


def find_chunks(
    conn: Connection, embedder: Embedder, question: str, document_id: UUID | None, top_k: int
) -> list[dict]:
    """The top_k chunks closest in meaning to the question. Used by /search and /ask.
    Raises 404 if document_id is given but doesn't exist."""
    if document_id is not None:
        exists = conn.execute("SELECT 1 FROM documents WHERE id = %s", (document_id,))
        if exists.fetchone() is None:
            raise HTTPException(404, "Document not found.")

    started = time.perf_counter()
    question_vector = embedder.embed([question])[0]
    embedded = time.perf_counter()

    # Only fixed strings go into the SQL text; every value is a parameter.
    conditions = ["c.embedding IS NOT NULL"]  # chunks stored before Week 4 have none
    if document_id is not None:
        conditions.append("c.document_id = %(document_id)s")
    rows = conn.execute(
        f"""
        SELECT c.document_id, d.filename, c.chunk_index, c.page_number, c.text,
               1 - (c.embedding <=> %(question)s) AS score
        FROM chunks c JOIN documents d ON d.id = c.document_id
        WHERE {" AND ".join(conditions)}
        ORDER BY c.embedding <=> %(question)s
        LIMIT %(top_k)s
        """,
        {"question": question_vector, "document_id": document_id, "top_k": top_k},
    ).fetchall()

    logger.info(
        "Search: embed %.0f ms, query %.0f ms, %d results",
        (embedded - started) * 1000, (time.perf_counter() - embedded) * 1000, len(rows),
    )
    return rows
