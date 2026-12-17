"""Document routes: upload (with ingestion), list, get one, list chunks, delete."""
import logging
import time
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

import pymupdf
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from psycopg import Connection
from pydantic import BaseModel

from app.config import Settings
from app.db import get_conn
from chunker import chunk_pages
from extract import PDF_HEADER, PageText, read_pages

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentOut(BaseModel):
    id: UUID
    filename: str
    size_bytes: int
    page_count: int
    status: str  # "ready", or "no_text" for scanned PDFs ("uploaded" for Week 2 rows)
    chunk_count: int
    created_at: datetime


class ChunkOut(BaseModel):
    chunk_index: int
    page_number: int
    text: str


# Documents with their chunk counts. LEFT JOIN keeps documents that have no
# chunks (count 0); GROUP BY d.id is enough because id is the primary key.
_SELECT_DOCUMENTS = """
    SELECT d.*, count(c.id) AS chunk_count
    FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
"""


@router.post("", status_code=201, response_model=DocumentOut)
def upload_document(file: UploadFile, request: Request, conn: Connection = Depends(get_conn)):
    settings: Settings = request.app.state.settings
    started = time.perf_counter()
    # Read at most one byte more than allowed: enough to know the file is too big
    # without loading a huge upload into memory.
    data = file.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, f"File is larger than {settings.max_upload_bytes} bytes.")
    filename = file.filename or "upload.pdf"

    # Slow work (parsing, chunking, embedding) happens before the transaction, so
    # the transaction only holds quick writes. The id is made here so chunks can use it.
    page_count, pages = _read_pdf(data, filename)
    document_id = uuid4()
    chunks = chunk_pages(pages, str(document_id), settings.chunk_size, settings.chunk_overlap)
    status = "ready" if chunks else "no_text"
    embedding_started = time.perf_counter()
    vectors = request.app.state.embedder.embed([c.text for c in chunks]) if chunks else []
    embedding_ms = (time.perf_counter() - embedding_started) * 1000

    with conn.transaction():
        doc = conn.execute(
            "INSERT INTO documents (id, filename, size_bytes, page_count, status)"
            " VALUES (%s, %s, %s, %s, %s) RETURNING *",
            (document_id, filename, len(data), page_count, status),
        ).fetchone()
        if chunks:
            conn.cursor().executemany(
                "INSERT INTO chunks (document_id, chunk_index, page_number, text, embedding)"
                " VALUES (%s, %s, %s, %s, %s)",
                [(document_id, c.chunk_index, c.page_number, c.text, vector)
                 for c, vector in zip(chunks, vectors)],
            )
        # Saved under the database id, never the user's file name: no clashes and
        # no "../../" path tricks. If the write fails, both INSERTs are rolled back.
        _pdf_path(settings, document_id).write_bytes(data)

    logger.info(
        "Ingested %s: %d pages, %d with text, %d chunks, status %s, embedding %.0f ms, total %.0f ms",
        filename, page_count, len(pages), len(chunks), status, embedding_ms,
        (time.perf_counter() - started) * 1000,
    )
    return {**doc, "chunk_count": len(chunks)}


@router.get("", response_model=list[DocumentOut])
def list_documents(conn: Connection = Depends(get_conn)):
    return conn.execute(_SELECT_DOCUMENTS + " GROUP BY d.id ORDER BY d.created_at DESC").fetchall()


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: UUID, conn: Connection = Depends(get_conn)):
    doc = conn.execute(
        _SELECT_DOCUMENTS + " WHERE d.id = %s GROUP BY d.id", (document_id,)
    ).fetchone()
    if doc is None:
        raise HTTPException(404, "Document not found.")
    return doc


@router.get("/{document_id}/chunks", response_model=list[ChunkOut])
def list_chunks(document_id: UUID, conn: Connection = Depends(get_conn)):
    if conn.execute("SELECT 1 FROM documents WHERE id = %s", (document_id,)).fetchone() is None:
        raise HTTPException(404, "Document not found.")
    return conn.execute(
        "SELECT chunk_index, page_number, text FROM chunks"
        " WHERE document_id = %s ORDER BY chunk_index",
        (document_id,),
    ).fetchall()


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: UUID, request: Request, conn: Connection = Depends(get_conn)):
    with conn.transaction():
        # ON DELETE CASCADE removes the document's chunks in the same statement.
        deleted = conn.execute(
            "DELETE FROM documents WHERE id = %s RETURNING id", (document_id,)
        ).fetchone()
    if deleted is None:
        raise HTTPException(404, "Document not found.")
    # Row first, file second: if removing the file fails we're left with an unused
    # file on disk, never with a row that points to a missing file.
    _pdf_path(request.app.state.settings, document_id).unlink(missing_ok=True)


def _read_pdf(data: bytes, filename: str) -> tuple[int, list[PageText]]:
    """Return (page count, pages that have text), or raise HTTP 400 if `data` isn't a usable PDF."""
    if not data.startswith(PDF_HEADER):
        raise HTTPException(400, "File is not a PDF.")
    try:
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            page_count = pdf.page_count
            pages = read_pages(pdf, source=filename)
    except pymupdf.FileDataError:
        raise HTTPException(400, "PDF is corrupted or unreadable.") from None
    if page_count == 0:
        raise HTTPException(400, "PDF has no pages.")
    return page_count, pages


def _pdf_path(settings: Settings, document_id: UUID) -> Path:
    return settings.upload_dir / f"{document_id}.pdf"
