"""Logging: one line per request, every line tagged with that request's id.

Example (an upload, then a question):
    2026-12-18 10:41:02 INFO    [3f9c1a2b] app.documents: Ingested handbook.pdf: 4 pages, ...
    2026-12-18 10:41:02 INFO    [3f9c1a2b] app.requests: POST /documents 201 431 ms
    2026-12-18 10:41:20 INFO    [77d0e5c4] app.ask: Ask: retrieve 25 ms, generate 17.9 s, ...

The id is also sent back in the X-Request-ID header, and in the body of a 500
error, so a user can report it and you can grep the logs for that request.
"""
import logging
import re
import time
from contextvars import ContextVar
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger("app.requests")

FORMAT = "%(asctime)s %(levelname)-7s [%(request_id)s] %(name)s: %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# One value per request, even with many requests at once: each request runs in
# its own task, and FastAPI copies the value into the thread that runs a route.
request_id: ContextVar[str] = ContextVar("request_id", default="-")

# An id sent by the caller is reused only if it looks like one. Anything else
# (newlines, very long text) could forge or flood log lines.
_SAFE_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")

_make_record = logging.getLogRecordFactory()


def _record_with_request_id(*args, **kwargs) -> logging.LogRecord:
    # Called for every log line from any module: attach the current request id
    # ("-" outside a request, e.g. at startup).
    record = _make_record(*args, **kwargs)
    record.request_id = request_id.get()
    return record


def configure_logging(level: str) -> None:
    """Send log lines to the terminal (or `docker compose logs`). Safe to call
    more than once: tests build many apps, and lines must not print twice."""
    logging.setLogRecordFactory(_record_with_request_id)
    root = logging.getLogger()
    if not any(getattr(h, "is_app_handler", False) for h in root.handlers):
        handler = logging.StreamHandler()
        handler.is_app_handler = True
        handler.setFormatter(logging.Formatter(FORMAT, DATE_FORMAT))
        root.addHandler(handler)
    root.setLevel(level)


def add_request_logging(app: FastAPI) -> None:
    """Log each request with its status and duration, and turn any error the
    routes didn't handle into a JSON 500 (the traceback goes to the log only)."""

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        sent_id = request.headers.get("x-request-id", "")
        rid = sent_id if _SAFE_ID.fullmatch(sent_id) else uuid4().hex[:8]
        token = request_id.set(rid)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Unhandled error in %s %s", request.method, request.url.path)
            response = JSONResponse(
                status_code=500, content={"detail": "Internal server error.", "request_id": rid}
            )
        ms = (time.perf_counter() - started) * 1000
        # Docker checks /health every 30 s: only shown with LOG_LEVEL=DEBUG.
        level = logging.DEBUG if request.url.path == "/health" else logging.INFO
        logger.log(level, "%s %s %d %.0f ms", request.method, request.url.path,
                   response.status_code, ms)
        response.headers["X-Request-ID"] = rid
        request_id.reset(token)
        return response
