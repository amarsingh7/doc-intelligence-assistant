from pathlib import Path

from fastapi import Request
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA_FILE = Path(__file__).with_name("schema.sql")


def create_pool(database_url: str) -> ConnectionPool:
    """A pool keeps a few connections open, so requests don't pay to connect each time."""

    def check(conn) -> None:
        # Runs each time a request borrows a connection. After a database restart
        # every pooled connection is dead, and the pool's default is to test them
        # one by one with growing pauses (measured: >5 s, so the request got 503).
        # One dead connection means the rest are dead too: replace them all now.
        try:
            ConnectionPool.check_connection(conn)
        except Exception:
            pool.drain()
            raise

    pool = ConnectionPool(
        database_url,
        kwargs={"row_factory": dict_row},  # rows come back as dicts: row["id"]
        check=check,
        timeout=5,  # seconds a request waits for a free connection before failing
        open=False,  # opened in app startup, so importing this module never touches the DB
    )
    return pool


def init_schema(pool: ConnectionPool) -> None:
    """Create tables that don't exist yet. A bigger project would use migrations (e.g. Alembic)."""
    with pool.connection() as conn:
        conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))


def get_conn(request: Request):
    """FastAPI dependency: lend one pooled connection to a request, then return it.

    Routes that write commit explicitly with `conn.transaction()`, so the
    response is only sent after the data is safely stored.
    """
    with request.app.state.pool.connection() as conn:
        yield conn
