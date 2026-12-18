import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from app.config import Settings
from app.main import create_app
from embeddings import Embedder

# API tests use their own database, so they never touch your dev data.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://rag:rag@localhost:5432/rag_test"
)


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """Create the test database if it's missing. Skip API tests if Postgres isn't running."""
    name = conninfo_to_dict(TEST_DATABASE_URL)["dbname"]
    try:
        server = make_conninfo(TEST_DATABASE_URL, dbname="postgres", connect_timeout=3)
        with psycopg.connect(server, autocommit=True) as conn:
            exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
            if not exists:
                conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    except psycopg.OperationalError:
        # Locally, skipping is friendlier. In CI (GitHub sets CI=true) a skip would hide
        # that the API tests never ran, so fail instead.
        if os.environ.get("CI"):
            pytest.fail("PostgreSQL not reachable in CI: check the workflow's postgres service.")
        pytest.skip("PostgreSQL not reachable. Start it with: docker compose up -d db")
    return TEST_DATABASE_URL


@pytest.fixture(scope="session")
def embedder() -> Embedder:
    """The real model, loaded once for the whole test run (a few seconds)."""
    return Embedder()


class FakeLLM:
    """Stands in for Ollama: returns `reply` (or raises `error`) and records every prompt.
    Tests stay fast and don't need Ollama running."""

    def __init__(self):
        self.reply = "I could not find this in the document."
        self.error: Exception | None = None
        self.on_generate = lambda: None  # lets a test look at the app mid-generation
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        self.on_generate()
        if self.error:
            raise self.error
        return self.reply


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def client(test_database_url, embedder, fake_llm, tmp_path):
    settings = Settings(database_url=test_database_url, upload_dir=tmp_path / "uploads")
    app = create_app(settings, embedder=embedder, llm=fake_llm)
    with TestClient(app) as client:  # `with` runs the app's startup and shutdown
        with app.state.pool.connection() as conn:
            conn.execute("TRUNCATE documents CASCADE")  # every test starts empty (CASCADE: chunks too)
        yield client
