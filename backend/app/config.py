from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings.

    Each field can be overridden by an environment variable with the same name
    (DATABASE_URL, UPLOAD_DIR, MAX_UPLOAD_BYTES) or by a line in backend/.env.
    The defaults match docker-compose.yml.
    """

    model_config = SettingsConfigDict(env_file=".env")

    database_url: str = "postgresql://rag:rag@localhost:5432/rag"
    upload_dir: Path = Path("data/uploads")
    max_upload_bytes: int = 20 * 1024 * 1024  # 20 MB
