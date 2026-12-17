"""Chat history: every /ask exchange is stored and listed per document (Week 6)."""
from pathlib import Path
from uuid import uuid4

from llm import LLMError

SAMPLES = Path(__file__).parent.parent / "samples"
CLEAN = SAMPLES / "01_clean_paper.pdf"
SCANNED = SAMPLES / "03_scanned_contract.pdf"


def upload(client, path: Path) -> dict:
    return client.post("/documents", files={"file": (path.name, path.read_bytes(), "application/pdf")}).json()


def ask(client, question: str, document_id: str):
    return client.post("/ask", json={"question": question, "document_id": document_id})


def history(client, document_id: str):
    return client.get(f"/documents/{document_id}/messages")


def test_answers_are_saved_in_order_with_their_citations(client, fake_llm):
    doc = upload(client, CLEAN)
    fake_llm.reply = "42 rooftop apiaries [1]."
    first = ask(client, "How many rooftop apiaries were studied?", doc["id"]).json()
    fake_llm.reply = "I could not find this in the document."
    second = ask(client, "Which agency funded the research?", doc["id"]).json()

    messages = history(client, doc["id"]).json()

    assert messages == [first, second]  # same fields as /ask returned, oldest first
    assert first["document_id"] == doc["id"]
    assert messages[0]["citations"][0]["page_number"] == 1
    assert "We studied 42 rooftop apiaries" in messages[0]["citations"][0]["text"]
    assert messages[1]["found"] is False


def test_history_is_per_document(client, fake_llm):
    clean = upload(client, CLEAN)
    scanned = upload(client, SCANNED)
    ask(client, "How many rooftop apiaries were studied?", clean["id"])

    assert len(history(client, clean["id"]).json()) == 1
    assert history(client, scanned["id"]).json() == []


def test_question_on_a_document_without_text_is_saved_as_not_found(client, fake_llm):
    scanned = upload(client, SCANNED)  # image-only PDF: no chunks

    body = ask(client, "Who signed the contract?", scanned["id"]).json()

    assert body["found"] is False
    assert fake_llm.prompts == []
    assert history(client, scanned["id"]).json() == [body]


def test_failed_answers_are_not_saved(client, fake_llm):
    doc = upload(client, CLEAN)
    fake_llm.error = LLMError("Cannot reach Ollama")

    assert ask(client, "How many rooftop apiaries were studied?", doc["id"]).status_code == 503
    assert history(client, doc["id"]).json() == []


def test_deleting_a_document_deletes_its_chat(client, fake_llm):
    doc = upload(client, CLEAN)
    ask(client, "How many rooftop apiaries were studied?", doc["id"])

    client.delete(f"/documents/{doc['id']}")

    with client.app.state.pool.connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM messages").fetchone()["n"] == 0


def test_document_deleted_while_answering_is_404(client, fake_llm):
    doc = upload(client, CLEAN)
    # The user deletes the document during the ~20 s the LLM takes.
    fake_llm.on_generate = lambda: client.delete(f"/documents/{doc['id']}")

    response = ask(client, "How many rooftop apiaries were studied?", doc["id"])

    assert response.status_code == 404


def test_history_of_unknown_document_is_404(client):
    assert history(client, str(uuid4())).status_code == 404


def test_browser_pages_on_localhost_may_call_the_api(client):
    # A browser asks first ("preflight") whether this page's origin may call the API.
    def preflight(origin):
        return client.options(
            "/ask", headers={"Origin": origin, "Access-Control-Request-Method": "POST"}
        )

    allowed = preflight("http://localhost:53124")  # Flutter web dev server, random port
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:53124"
    assert "access-control-allow-origin" not in preflight("https://evil.example").headers
