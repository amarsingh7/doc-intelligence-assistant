from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

import llm
from chunker import check_chunk_sizes
from embeddings import DEFAULT_MODEL


class Settings(BaseSettings):
    """App settings.

    Each field can be overridden by an environment variable with the same name
    (DATABASE_URL, CHUNK_SIZE, ...) or by a line in backend/.env.
    The defaults match docker-compose.yml.
    """

    model_config = SettingsConfigDict(env_file=".env")

    database_url: str = "postgresql://rag:rag@localhost:5432/rag"
    upload_dir: Path = Path("data/uploads")
    max_upload_bytes: int = 20 * 1024 * 1024  # 20 MB
    chunk_size: int = 800  # characters; see docs/weeks/week-01 for why
    chunk_overlap: int = 100
    embedding_model: str = DEFAULT_MODEL  # its vector size must match schema.sql
    llm_model: str = llm.DEFAULT_MODEL  # any model you've pulled: `ollama list`
    ollama_url: str = llm.DEFAULT_URL
    llm_timeout_seconds: float = 180.0  # CPU-only answers take tens of seconds
    # Web pages allowed to call the API from a browser (CORS). The Flutter web dev
    # server runs on a random localhost port. Mobile and desktop apps ignore CORS.
    cors_origin_regex: str = r"http://(localhost|127\.0\.0\.1)(:\d+)?"

    @model_validator(mode="after")
    def _chunk_sizes_are_valid(self) -> "Settings":
        # Fail at startup, not on the first upload.
        check_chunk_sizes(self.chunk_size, self.chunk_overlap)
        return self
