import time
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest

SAMPLES = Path(__file__).parent.parent / "samples"
CLEAN = SAMPLES / "01_clean_paper.pdf"
TWO_COLUMN = SAMPLES / "02_two_column_table.pdf"
SCANNED = SAMPLES / "03_scanned_contract.pdf"


def upload(client, path: Path):
    return client.post("/documents", files={"file": (path.name, path.read_bytes(), "application/pdf")})


def stored_file(client, doc_id: str) -> Path:
    return client.app.state.settings.upload_dir / f"{doc_id}.pdf"


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_upload_stores_metadata_and_file(client):
    response = upload(client, CLEAN)

    assert response.status_code == 201
    doc = response.json()
    assert doc["filename"] == "01_clean_paper.pdf"
    assert doc["page_count"] == 4
    assert doc["size_bytes"] == CLEAN.stat().st_size
    assert doc["status"] == "ready"
    assert doc["chunk_count"] == 12  # same as the Week 1 CLI with 800/100
    assert stored_file(client, doc["id"]).read_bytes() == CLEAN.read_bytes()


def test_uploaded_chunks_can_be_inspected(client):
    doc = upload(client, CLEAN).json()

    chunks = client.get(f"/documents/{doc['id']}/chunks").json()
    assert [c["chunk_index"] for c in chunks] == list(range(12))
    assert [c["page_number"] for c in chunks] == [1, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4]
    assert "We studied 42 rooftop apiaries" in chunks[0]["text"]
    assert client.get(f"/documents/{uuid4()}/chunks").status_code == 404


def test_scanned_pdf_is_stored_as_no_text(client):
    response = upload(client, SCANNED)

    assert response.status_code == 201
    doc = response.json()
    assert (doc["status"], doc["page_count"], doc["chunk_count"]) == ("no_text", 2, 0)
    assert client.get(f"/documents/{doc['id']}/chunks").json() == []


def test_chunk_settings_are_used(client, monkeypatch):
    monkeypatch.setattr(client.app.state.settings, "chunk_size", 300)
    monkeypatch.setattr(client.app.state.settings, "chunk_overlap", 50)

    assert upload(client, CLEAN).json()["chunk_count"] == 35  # measured in Week 1


@pytest.mark.parametrize(
    "data", [b"", b"just some text", b"%PDF-1.7 header but no real content"]
)
def test_upload_rejects_non_pdf_and_stores_nothing(client, data):
    response = client.post("/documents", files={"file": ("fake.pdf", data, "application/pdf")})

    assert response.status_code == 400
    assert client.get("/documents").json() == []
    assert list(client.app.state.settings.upload_dir.iterdir()) == []


def _nothing_stored(client) -> bool:
    with client.app.state.pool.connection() as conn:
        rows = conn.execute("SELECT (SELECT count(*) FROM documents) + (SELECT count(*) FROM chunks) AS n")
        no_rows = rows.fetchone()["n"] == 0
    return no_rows and list(client.app.state.settings.upload_dir.iterdir()) == []


def test_embedding_failure_stores_nothing(client, monkeypatch):
    def crash(texts):
        raise RuntimeError("embedding model crashed")

    monkeypatch.setattr(client.app.state.embedder, "embed", crash)

    response = upload(client, CLEAN)
    # The traceback goes to the log; the caller gets a short JSON error (app/logs.py).
    assert response.status_code == 500
    assert response.json()["detail"] == "Internal server error."
    # Embedding runs before anything is written, so there's nothing to undo.
    assert _nothing_stored(client)


def test_disk_failure_rolls_back_the_rows(client, monkeypatch):
    def disk_full(self, data):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(Path, "write_bytes", disk_full)

    assert upload(client, CLEAN).status_code == 500
    # The document and chunk INSERTs were in the same transaction as the file write.
    assert _nothing_stored(client)


def test_upload_too_large_is_413(client, monkeypatch):
    monkeypatch.setattr(client.app.state.settings, "max_upload_bytes", 1000)

    assert upload(client, CLEAN).status_code == 413
    assert client.get("/documents").json() == []


def test_upload_without_file_is_422(client):
    assert client.post("/documents").status_code == 422


def test_list_is_newest_first(client):
    first = upload(client, CLEAN).json()
    second = upload(client, TWO_COLUMN).json()

    listed = client.get("/documents").json()
    assert [d["id"] for d in listed] == [second["id"], first["id"]]
    assert [d["chunk_count"] for d in listed] == [9, 12]  # 9: tables as rows (was 8)


def test_get_one_document(client):
    doc = upload(client, CLEAN).json()

    assert client.get(f"/documents/{doc['id']}").json() == doc
    assert client.get(f"/documents/{uuid4()}").status_code == 404
    assert client.get("/documents/not-a-uuid").status_code == 422


def test_delete_removes_row_chunks_and_file(client):
    doc = upload(client, CLEAN).json()

    assert client.delete(f"/documents/{doc['id']}").status_code == 204
    assert not stored_file(client, doc["id"]).exists()
    with client.app.state.pool.connection() as conn:
        left = conn.execute("SELECT count(*) AS n FROM chunks WHERE document_id = %s", (doc["id"],))
        assert left.fetchone()["n"] == 0  # removed by ON DELETE CASCADE
    assert client.get(f"/documents/{doc['id']}").status_code == 404
    assert client.delete(f"/documents/{doc['id']}").status_code == 404


def test_recovers_quickly_after_database_restart(client, test_database_url):
    assert client.get("/documents").status_code == 200  # pool is warm
    # What a restart does to the app: the server closes every connection the pool holds.
    with psycopg.connect(test_database_url, autocommit=True) as admin:
        admin.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
            " WHERE datname = current_database() AND pid <> pg_backend_pid()"
        )

    start = time.monotonic()
    assert client.get("/documents").status_code == 200
    assert time.monotonic() - start < 1


def test_database_down_gives_503(client):
    client.app.state.pool.close()  # simulate losing the database

    assert client.get("/documents").status_code == 503
