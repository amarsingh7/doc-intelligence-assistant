"""FastAPI app. Run from backend/:  uvicorn app.main:app --reload"""
import logging
from contextlib import asynccontextmanager

import psycopg
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from psycopg import Connection
from psycopg_pool import PoolTimeout

from app import documents
from app.config import Settings
from app.db import create_pool, get_conn, init_schema

# Show our own INFO logs (e.g. "Ingested ...") next to uvicorn's.
logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own Settings (test database, temp folder)."""
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Runs once at startup (before `yield`) and once at shutdown (after it).
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        pool = create_pool(settings.database_url)
        try:
            pool.open(wait=True, timeout=10)
        except PoolTimeout as e:
            raise RuntimeError(
                "Cannot connect to PostgreSQL. Is it running? (docker compose up -d db)"
            ) from e
        init_schema(pool)
        app.state.settings = settings
        app.state.pool = pool
        yield
        pool.close()

    app = FastAPI(title="Document Intelligence Assistant", lifespan=lifespan)
    app.include_router(documents.router)

    @app.exception_handler(psycopg.OperationalError)
    async def database_unavailable(request: Request, exc: psycopg.OperationalError):
        # Connection-level failures (DB down, pool exhausted): 503 instead of a bare 500.
        logger.error("Database unavailable: %s", exc)
        return JSONResponse(status_code=503, content={"detail": "Database unavailable."})

    @app.get("/health")
    def health(conn: Connection = Depends(get_conn)):
        conn.execute("SELECT 1")
        return {"status": "ok"}

    return app


app = create_app()
