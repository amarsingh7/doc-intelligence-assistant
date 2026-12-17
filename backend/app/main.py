"""FastAPI app. Run from backend/:  uvicorn app.main:app --reload"""
import logging
from contextlib import asynccontextmanager

import psycopg
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from psycopg import Connection
from psycopg_pool import PoolTimeout

from app import ask, documents, search
from app.config import Settings
from app.db import create_pool, get_conn, init_database
from app.logs import add_request_logging, configure_logging
from embeddings import Embedder
from llm import LLM, OllamaLLM

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None, embedder: Embedder | None = None, llm: LLM | None = None
) -> FastAPI:
    """Build the app. Tests pass their own Settings (test database, temp folder),
    one shared Embedder (so the model loads once per test run), and a fake LLM."""
    settings = settings or Settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Runs once at startup (before `yield`) and once at shutdown (after it).
        logger.info("Starting with %s", settings.describe())
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        model = embedder or Embedder(settings.embedding_model)  # slow: loads the model
        pool = create_pool(settings.database_url)
        try:
            init_database(settings.database_url, model.dimension)
            pool.open(wait=True, timeout=10)
        except (psycopg.OperationalError, PoolTimeout) as e:
            raise RuntimeError(
                "Cannot connect to PostgreSQL. Is it running? (docker compose up -d db)"
            ) from e
        app.state.settings = settings
        app.state.embedder = model
        app.state.pool = pool
        app.state.llm = llm
        if llm is None:
            app.state.llm = OllamaLLM(
                settings.llm_model, settings.ollama_url, settings.llm_timeout_seconds
            )
            # Only a warning: if Ollama is down, upload and search still work,
            # and /ask answers 503 until it's back.
            problem = app.state.llm.check()
            if problem:
                logger.warning("LLM check: %s (/ask will answer 503 until this is fixed)", problem)
            else:
                logger.info("Ollama is reachable and has %s", settings.llm_model)
        yield
        pool.close()

    app = FastAPI(title="Document Intelligence Assistant", lifespan=lifespan)
    # Order matters: the middleware added last runs first. CORS goes outside the
    # request log, so even a 500 from the log middleware carries CORS headers and
    # the web app sees the real error instead of a "CORS error".
    add_request_logging(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=settings.cors_origin_regex,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],  # let browser code read the request id
    )
    app.include_router(documents.router)
    app.include_router(search.router)
    app.include_router(ask.router)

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
