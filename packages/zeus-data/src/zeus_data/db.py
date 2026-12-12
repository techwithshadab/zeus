"""Engine factory: read-only, bounded pool, config only from ``DATABASE_URL``."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import Connection, Engine
from zeus_core.settings import DatabaseSettings


def create_readonly_engine(
    settings: DatabaseSettings | str, *, pool_size: int = 5, max_overflow: int = 5
) -> Engine:
    """A sync engine whose transactions are ``READ ONLY`` (belt-and-braces over the DB role)."""
    url = settings if isinstance(settings, str) else settings.sqlalchemy_url
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(
        url,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        connect_args={"application_name": "zeus-data", "connect_timeout": 5},
    )
    return engine.execution_options(postgresql_readonly=True)


@contextmanager
def read_connection(engine: Engine) -> Iterator[Connection]:
    """One short read-only transaction; always rolled back (nothing to commit)."""
    with engine.connect() as conn:
        try:
            yield conn
        finally:
            conn.rollback()
