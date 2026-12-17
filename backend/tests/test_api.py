import time
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest

SAMPLES = Path(__file__).parent.parent / "samples"
CLEAN = SAMPLES / "01_clean_paper.pdf"
TWO_COLUMN = SAMPLES / "02_two_column_table.pdf"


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
    assert doc["status"] == "uploaded"
    assert stored_file(client, doc["id"]).read_bytes() == CLEAN.read_bytes()


@pytest.mark.parametrize(
    "data", [b"", b"just some text", b"%PDF-1.7 header but no real content"]
)
def test_upload_rejects_non_pdf_and_stores_nothing(client, data):
    response = client.post("/documents", files={"file": ("fake.pdf", data, "application/pdf")})

    assert response.status_code == 400
    assert client.get("/documents").json() == []
    assert list(client.app.state.settings.upload_dir.iterdir()) == []


def test_upload_too_large_is_413(client, monkeypatch):
    monkeypatch.setattr(client.app.state.settings, "max_upload_bytes", 1000)

    assert upload(client, CLEAN).status_code == 413
    assert client.get("/documents").json() == []


def test_upload_without_file_is_422(client):
    assert client.post("/documents").status_code == 422


def test_list_is_newest_first(client):
    first = upload(client, CLEAN).json()
    second = upload(client, TWO_COLUMN).json()

    ids = [d["id"] for d in client.get("/documents").json()]
    assert ids == [second["id"], first["id"]]


def test_get_one_document(client):
    doc = upload(client, CLEAN).json()

    assert client.get(f"/documents/{doc['id']}").json() == doc
    assert client.get(f"/documents/{uuid4()}").status_code == 404
    assert client.get("/documents/not-a-uuid").status_code == 422


def test_delete_removes_row_and_file(client):
    doc = upload(client, CLEAN).json()

    assert client.delete(f"/documents/{doc['id']}").status_code == 204
    assert not stored_file(client, doc["id"]).exists()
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
