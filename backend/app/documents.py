"""Document routes: upload, list, get one, delete."""
from datetime import datetime
from pathlib import Path
from uuid import UUID

import pymupdf
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from psycopg import Connection
from pydantic import BaseModel

from app.config import Settings
from app.db import get_conn
from extract import PDF_HEADER

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentOut(BaseModel):
    id: UUID
    filename: str
    size_bytes: int
    page_count: int
    status: str
    created_at: datetime


@router.post("", status_code=201, response_model=DocumentOut)
def upload_document(file: UploadFile, request: Request, conn: Connection = Depends(get_conn)):
    settings: Settings = request.app.state.settings
    # Read at most one byte more than allowed: enough to know the file is too big
    # without loading a huge upload into memory.
    data = file.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, f"File is larger than {settings.max_upload_bytes} bytes.")
    page_count = _count_pdf_pages(data)

    with conn.transaction():
        doc = conn.execute(
            "INSERT INTO documents (filename, size_bytes, page_count)"
            " VALUES (%s, %s, %s) RETURNING *",
            (file.filename or "upload.pdf", len(data), page_count),
        ).fetchone()
        # Saved under the database id, never the user's file name: no clashes and
        # no "../../" path tricks. If the write fails, the INSERT is rolled back.
        _pdf_path(settings, doc["id"]).write_bytes(data)
    return doc


@router.get("", response_model=list[DocumentOut])
def list_documents(conn: Connection = Depends(get_conn)):
    return conn.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: UUID, conn: Connection = Depends(get_conn)):
    doc = conn.execute("SELECT * FROM documents WHERE id = %s", (document_id,)).fetchone()
    if doc is None:
        raise HTTPException(404, "Document not found.")
    return doc


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: UUID, request: Request, conn: Connection = Depends(get_conn)):
    with conn.transaction():
        deleted = conn.execute(
            "DELETE FROM documents WHERE id = %s RETURNING id", (document_id,)
        ).fetchone()
    if deleted is None:
        raise HTTPException(404, "Document not found.")
    # Row first, file second: if removing the file fails we're left with an unused
    # file on disk, never with a row that points to a missing file.
    _pdf_path(request.app.state.settings, document_id).unlink(missing_ok=True)


def _count_pdf_pages(data: bytes) -> int:
    """Return the page count, or raise HTTP 400 if `data` isn't a usable PDF."""
    if not data.startswith(PDF_HEADER):
        raise HTTPException(400, "File is not a PDF.")
    try:
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            page_count = pdf.page_count
    except pymupdf.FileDataError:
        raise HTTPException(400, "PDF is corrupted or unreadable.") from None
    if page_count == 0:
        raise HTTPException(400, "PDF has no pages.")
    return page_count


def _pdf_path(settings: Settings, document_id: UUID) -> Path:
    return settings.upload_dir / f"{document_id}.pdf"
