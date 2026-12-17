from pathlib import Path

import psycopg
from fastapi import Request
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA_FILE = Path(__file__).with_name("schema.sql")


def init_database(database_url: str, embedding_dimension: int) -> None:
    """Create missing tables and columns, then check the embedding column fits the model.

    Uses its own connection: pooled connections need the `vector` type, which
    only exists once schema.sql has run. A bigger project would use migrations.
    """
    with psycopg.connect(database_url, autocommit=True, connect_timeout=5) as conn:
        conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
        # For a vector column, Postgres stores the dimension count as its "type modifier".
        (column_dimension,) = conn.execute(
            "SELECT atttypmod FROM pg_attribute"
            " WHERE attrelid = 'chunks'::regclass AND attname = 'embedding'"
        ).fetchone()
    if column_dimension != embedding_dimension:
        raise RuntimeError(
            f"The embedding model makes {embedding_dimension}-number vectors, but "
            f"chunks.embedding is vector({column_dimension}). Use a {column_dimension}-dimension "
            "model, or change the column in schema.sql and re-ingest every document."
        )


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
        configure=register_vector,  # numpy arrays <-> pgvector `vector` values
        check=check,
        timeout=5,  # seconds a request waits for a free connection before failing
        open=False,  # opened in app startup, so importing this module never touches the DB
    )
    return pool


def get_conn(request: Request):
    """FastAPI dependency: lend one pooled connection to a request, then return it.

    Routes that write commit explicitly with `conn.transaction()`, so the
    response is only sent after the data is safely stored.
    """
    with request.app.state.pool.connection() as conn:
        yield conn
