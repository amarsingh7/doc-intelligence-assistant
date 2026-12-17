"""OllamaLLM without a running Ollama: the HTTP call is replaced, except in
the last test, which connects to a port nothing listens on."""
import httpx2 as httpx
import pytest

import llm
from llm import LLMError, OllamaLLM


def reply_with(monkeypatch, response=None, error=None) -> list[dict]:
    """Replace httpx.post inside llm.py; return the list of requests it receives."""
    sent = []

    def fake_post(url, json, timeout):
        sent.append({"url": url, "json": json, "timeout": timeout})
        if error:
            raise error
        return response

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    return sent


def test_generate_returns_the_answer_text(monkeypatch):
    sent = reply_with(monkeypatch, httpx.Response(200, json={"response": "  42 apiaries [1].\n"}))

    answer = OllamaLLM("llama3.2:3b", "http://127.0.0.1:11434", timeout=60).generate("Q?")

    assert answer == "42 apiaries [1]."
    [request] = sent
    assert request["url"] == "http://127.0.0.1:11434/api/generate"
    assert request["json"]["model"] == "llama3.2:3b"
    assert request["json"]["prompt"] == "Q?"
    assert request["json"]["stream"] is False
    assert request["json"]["options"] == {"temperature": 0, "num_ctx": 4096}
    assert request["timeout"] == 60


def test_missing_model_says_how_to_download_it(monkeypatch):
    reply_with(monkeypatch, httpx.Response(404, json={"error": "model 'x' not found"}))

    with pytest.raises(LLMError, match="ollama pull x"):
        OllamaLLM("x").generate("Q?")


def test_server_error_is_llm_error(monkeypatch):
    reply_with(monkeypatch, httpx.Response(500, text="out of memory"))

    with pytest.raises(LLMError, match="500: out of memory"):
        OllamaLLM().generate("Q?")


def test_timeout_is_llm_error(monkeypatch):
    reply_with(monkeypatch, error=httpx.ReadTimeout("timed out"))

    with pytest.raises(LLMError, match="longer than 5 s"):
        OllamaLLM(timeout=5).generate("Q?")


def test_ollama_not_running_is_llm_error():
    # Port 1 on this machine: nothing listens there, so the connection is refused.
    with pytest.raises(LLMError, match="Is it running?"):
        OllamaLLM(base_url="http://127.0.0.1:1", timeout=10).generate("Q?")


# check(): the startup warning in app/main.py


def tags_reply(monkeypatch, response):
    monkeypatch.setattr(llm.httpx, "get", lambda url, timeout: response)


def test_check_passes_when_the_model_is_there(monkeypatch):
    tags_reply(monkeypatch, httpx.Response(200, json={"models": [{"name": "llama3.2:3b"}]}))

    assert OllamaLLM("llama3.2:3b").check() is None


def test_check_accepts_a_name_without_tag(monkeypatch):
    tags_reply(monkeypatch, httpx.Response(200, json={"models": [{"name": "llama3.2:latest"}]}))

    assert OllamaLLM("llama3.2").check() is None


def test_check_reports_a_missing_model(monkeypatch):
    tags_reply(monkeypatch, httpx.Response(200, json={"models": [{"name": "qwen3:4b"}]}))

    assert "ollama pull llama3.2:3b" in OllamaLLM("llama3.2:3b").check()


@pytest.mark.parametrize(
    "response",
    [httpx.Response(200, text="<html>not ollama</html>"), httpx.Response(200, json={"ok": 1}),
     httpx.Response(500, text="boom")],
)
def test_check_reports_a_server_that_is_not_ollama(monkeypatch, response):
    tags_reply(monkeypatch, response)

    assert "not like Ollama" in OllamaLLM().check()


def test_check_reports_ollama_not_running():
    assert "Is it running?" in OllamaLLM(base_url="http://127.0.0.1:1").check()
