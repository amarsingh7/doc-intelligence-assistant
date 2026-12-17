"""Request logging, request ids and the JSON 500 (app/logs.py), and the settings
that control logging (app/config.py)."""
import logging
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings

CLEAN = Path(__file__).parent.parent / "samples" / "01_clean_paper.pdf"


def _records(caplog, logger_name: str) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == logger_name]


def test_every_response_has_a_request_id(client):
    first = client.get("/documents").headers["X-Request-ID"]
    second = client.get("/documents").headers["X-Request-ID"]

    assert re.fullmatch(r"[0-9a-f]{8}", first)
    assert first != second


def test_a_safe_request_id_from_the_caller_is_kept(client):
    response = client.get("/documents", headers={"X-Request-ID": "proxy-123.abc_X"})

    assert response.headers["X-Request-ID"] == "proxy-123.abc_X"


@pytest.mark.parametrize("sent", ["has spaces", "a" * 65, "semi;colon", ""])
def test_an_unsafe_request_id_is_replaced(client, sent):
    response = client.get("/documents", headers={"X-Request-ID": sent})

    assert re.fullmatch(r"[0-9a-f]{8}", response.headers["X-Request-ID"])


def test_each_request_is_logged_with_status_and_duration(client, caplog):
    caplog.set_level(logging.INFO)

    response = client.get("/documents/not-a-uuid")

    [record] = _records(caplog, "app.requests")
    assert re.fullmatch(r"GET /documents/not-a-uuid 422 \d+ ms", record.getMessage())
    assert record.request_id == response.headers["X-Request-ID"]


def test_route_log_lines_carry_the_same_request_id(client, caplog):
    # The upload route runs in a worker thread: the id must follow it there.
    caplog.set_level(logging.INFO)

    response = client.post(
        "/documents", files={"file": (CLEAN.name, CLEAN.read_bytes(), "application/pdf")}
    )

    [ingested] = [r for r in _records(caplog, "app.documents") if "Ingested" in r.getMessage()]
    assert ingested.request_id == response.headers["X-Request-ID"]


def test_health_checks_are_logged_only_at_debug(client, caplog):
    caplog.set_level(logging.INFO)
    client.get("/health")
    assert _records(caplog, "app.requests") == []

    caplog.set_level(logging.DEBUG)
    client.get("/health")
    assert [r.levelno for r in _records(caplog, "app.requests")] == [logging.DEBUG]


def test_unhandled_error_is_a_json_500_with_the_request_id(client, monkeypatch, caplog):
    def crash(texts):
        raise RuntimeError("embedding model crashed")

    monkeypatch.setattr(client.app.state.embedder, "embed", crash)
    caplog.set_level(logging.INFO)

    response = client.post(
        "/documents", files={"file": (CLEAN.name, CLEAN.read_bytes(), "application/pdf")}
    )

    assert response.status_code == 500
    rid = response.headers["X-Request-ID"]
    # The caller sees no traceback or internal message, only an id to report.
    assert response.json() == {"detail": "Internal server error.", "request_id": rid}
    error, request_line = _records(caplog, "app.requests")
    assert error.levelno == logging.ERROR and error.request_id == rid
    assert "embedding model crashed" in str(error.exc_info[1])  # full traceback in the log
    assert request_line.getMessage().startswith("POST /documents 500")


def test_a_500_still_has_cors_headers(client, monkeypatch):
    # Without them the browser hides the 500 and the web app only sees a "CORS error".
    monkeypatch.setattr(client.app.state.embedder, "embed", lambda texts: 1 / 0)

    response = client.post(
        "/documents",
        files={"file": (CLEAN.name, CLEAN.read_bytes(), "application/pdf")},
        headers={"Origin": "http://localhost:53124"},
    )

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == "http://localhost:53124"
    assert "x-request-id" in response.headers["access-control-expose-headers"].lower()


def test_log_level_setting():
    assert Settings(log_level="debug").log_level == "DEBUG"
    with pytest.raises(ValidationError):
        Settings(log_level="LOUD")


def test_settings_summary_leaves_out_the_password():
    settings = Settings(database_url="postgresql://rag:s3cret-pw@db:5432/rag")

    summary = settings.describe()

    assert "database db:5432/rag" in summary
    assert "s3cret-pw" not in summary
