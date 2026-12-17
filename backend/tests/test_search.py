from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

SAMPLES = Path(__file__).parent.parent / "samples"
CLEAN = SAMPLES / "01_clean_paper.pdf"
TWO_COLUMN = SAMPLES / "02_two_column_table.pdf"


def upload(client, path: Path) -> dict:
    response = client.post("/documents", files={"file": (path.name, path.read_bytes(), "application/pdf")})
    return response.json()


def search(client, question: str, **extra):
    return client.post("/search", json={"question": question, **extra})


def test_uploaded_chunks_have_embeddings(client):
    doc = upload(client, CLEAN)

    with client.app.state.pool.connection() as conn:
        row = conn.execute(
            "SELECT count(*) AS n FROM chunks WHERE document_id = %s AND embedding IS NOT NULL",
            (doc["id"],),
        ).fetchone()
    assert row["n"] == doc["chunk_count"] == 12


def test_search_finds_the_passage_with_the_answer(client):
    doc = upload(client, CLEAN)

    response = search(client, "How many rooftop apiaries were studied?", document_id=doc["id"], top_k=3)

    assert response.status_code == 200
    results = response.json()["results"]
    assert len(results) == 3
    assert "We studied 42 rooftop apiaries" in results[0]["text"]
    assert results[0]["page_number"] == 1
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True)


def test_document_id_limits_the_search(client):
    clean = upload(client, CLEAN)
    upload(client, TWO_COLUMN)

    everywhere = search(client, "What was the total Q3 revenue?").json()["results"]
    only_clean = search(client, "What was the total Q3 revenue?", document_id=clean["id"]).json()["results"]

    assert everywhere[0]["filename"] == "02_two_column_table.pdf"
    assert {r["filename"] for r in only_clean} == {"01_clean_paper.pdf"}


def test_search_with_no_documents_returns_nothing(client):
    assert search(client, "anything").json() == {"question": "anything", "results": []}


@pytest.mark.parametrize(
    "body", [{"question": "   "}, {"question": "x", "top_k": 0}, {"question": "x", "top_k": 21}, {}]
)
def test_invalid_search_requests_are_422(client, body):
    assert client.post("/search", json=body).status_code == 422


def test_unknown_document_is_404(client):
    assert search(client, "anything", document_id=str(uuid4())).status_code == 404


class TenDimensionEmbedder:
    dimension = 10


def test_startup_fails_if_model_does_not_fit_the_column(test_database_url, tmp_path):
    settings = Settings(database_url=test_database_url, upload_dir=tmp_path)
    app = create_app(settings, embedder=TenDimensionEmbedder())

    with pytest.raises(RuntimeError, match=r"vector\(384\)"):
        with TestClient(app):
            pass
