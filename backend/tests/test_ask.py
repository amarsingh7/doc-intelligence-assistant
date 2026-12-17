from pathlib import Path
from uuid import uuid4

import pytest

from llm import LLMError
from rag import NOT_FOUND

SAMPLES = Path(__file__).parent.parent / "samples"
CLEAN = SAMPLES / "01_clean_paper.pdf"


def upload(client, path: Path) -> dict:
    response = client.post("/documents", files={"file": (path.name, path.read_bytes(), "application/pdf")})
    return response.json()


def ask(client, question: str, **extra):
    return client.post("/ask", json={"question": question, **extra})


def test_answer_cites_the_passage_and_its_page(client, fake_llm):
    doc = upload(client, CLEAN)
    fake_llm.reply = "The study covered 42 rooftop apiaries [1]."

    response = ask(client, "How many rooftop apiaries were studied?", document_id=doc["id"])

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "The study covered 42 rooftop apiaries [1]."
    assert body["found"] is True
    [citation] = body["citations"]
    assert citation["number"] == 1
    assert citation["page_number"] == 1
    assert "We studied 42 rooftop apiaries" in citation["text"]
    # The LLM was given the question and the retrieved passage.
    [prompt] = fake_llm.prompts
    assert "Question: How many rooftop apiaries were studied?" in prompt
    assert "We studied 42 rooftop apiaries" in prompt


def test_top_k_sets_how_many_passages_the_llm_sees(client, fake_llm):
    upload(client, CLEAN)

    ask(client, "How many rooftop apiaries were studied?", top_k=2)

    [prompt] = fake_llm.prompts
    assert "[2] (01_clean_paper.pdf" in prompt
    assert "[3]" not in prompt


def test_a_cited_section_number_becomes_the_passage_number(client, fake_llm):
    # What llama3.2:3b really answered in Week 7 (q41): it cited the handbook's section 4.3.
    doc = upload(client, SAMPLES / "04_employee_handbook.pdf")
    fake_llm.reply = "The nightly hotel limit in Kochi is Rs 4,000. [4.3]"

    body = ask(client, "What is the nightly hotel limit in Kochi?", document_id=doc["id"]).json()

    [citation] = body["citations"]
    assert body["answer"] == f"The nightly hotel limit in Kochi is Rs 4,000. [{citation['number']}]"
    assert "4.3 Hotels" in citation["text"] and "Rs 4,000" in citation["text"]


def test_made_up_citations_are_dropped(client, fake_llm):
    upload(client, CLEAN)
    fake_llm.reply = "42 apiaries [1], see also [9]."

    body = ask(client, "How many rooftop apiaries were studied?", top_k=3).json()

    assert [c["number"] for c in body["citations"]] == [1]


def test_not_found_answer_has_no_citations(client, fake_llm):
    upload(client, CLEAN)
    fake_llm.reply = "I could not find this in the document. It may be in [2]."

    body = ask(client, "What was the total budget of the study?").json()

    assert body["answer"] == NOT_FOUND
    assert body["found"] is False
    assert body["citations"] == []


def test_no_documents_means_not_found_without_calling_the_llm(client, fake_llm):
    body = ask(client, "anything").json()

    assert body["found"] is False
    assert fake_llm.prompts == []


def test_llm_failure_is_503(client, fake_llm):
    upload(client, CLEAN)
    fake_llm.error = LLMError("Cannot reach Ollama at http://127.0.0.1:11434. Is it running?")

    response = ask(client, "How many rooftop apiaries were studied?")

    assert response.status_code == 503
    assert "Is it running?" in response.json()["detail"]


def test_database_connection_is_returned_before_generating(client, fake_llm):
    upload(client, CLEAN)
    pool = client.app.state.pool
    in_use = []
    fake_llm.on_generate = lambda: in_use.append(
        pool.get_stats()["pool_size"] - pool.get_stats()["pool_available"]
    )

    ask(client, "How many rooftop apiaries were studied?")

    assert in_use == [0]


def test_unknown_document_is_404(client, fake_llm):
    assert ask(client, "anything", document_id=str(uuid4())).status_code == 404
    assert fake_llm.prompts == []


@pytest.mark.parametrize(
    "body", [{"question": "  "}, {"question": "x", "top_k": 0}, {"question": "x", "top_k": 11}, {}]
)
def test_invalid_ask_requests_are_422(client, body):
    assert client.post("/ask", json=body).status_code == 422
