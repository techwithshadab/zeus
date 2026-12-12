"""Pytest fixtures for a throwaway ``zeus_test`` database (imported by test conftests only).

Admin credentials come from the environment, never from files:
``ZEUS_TEST_ADMIN_URL`` (a ``postgresql://`` URL to the maintenance DB), or
``POSTGRES_USER`` / ``POSTGRES_PASSWORD`` [/ ``POSTGRES_HOST`` / ``POSTGRES_PORT``].
Tests skip with a clear message when the server is unreachable.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Connection, Engine, make_url

# DB tests exercise the warehouse queries; live-mode tests override the mode explicitly.
os.environ.setdefault("DATA_MODE", "warehouse")

TEST_DB = "zeus_test"
FIXTURE_SQL = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "serving.sql"

_ENGINE: Engine | None = None
_SKIP_REASON: str | None = None


def _admin_url() -> URL | None:
    raw = os.environ.get("ZEUS_TEST_ADMIN_URL")
    if raw:
        url = make_url(raw)
    elif os.environ.get("POSTGRES_USER"):
        url = URL.create(
            "postgresql",
            username=os.environ["POSTGRES_USER"],
            password=os.environ.get("POSTGRES_PASSWORD"),
            host=os.environ.get("POSTGRES_HOST", "localhost"),
            port=int(os.environ.get("POSTGRES_PORT", "5432")),
            database="postgres",
        )
    else:
        return None
    return url.set(drivername="postgresql+psycopg")


def _setup() -> Engine:
    admin = _admin_url()
    if admin is None:
        raise RuntimeError(
            "set ZEUS_TEST_ADMIN_URL or POSTGRES_USER/POSTGRES_PASSWORD to run DB tests"
        )
    admin_engine = create_engine(
        admin, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3}
    )
    try:
        with admin_engine.connect() as conn:
            exists = conn.execute(
                text("select 1 from pg_database where datname = :d"), {"d": TEST_DB}
            ).first()
            if not exists:
                conn.execute(text(f'create database "{TEST_DB}"'))
    finally:
        admin_engine.dispose()

    engine = create_engine(admin.set(database=TEST_DB), connect_args={"connect_timeout": 3})
    with engine.begin() as conn:
        conn.execute(text("create extension if not exists postgis"))
        conn.execute(text("create extension if not exists pg_trgm"))
        conn.execute(text("drop schema if exists serving cascade"))
        conn.exec_driver_sql(FIXTURE_SQL.read_text())
    return engine


def get_test_engine() -> Engine:
    """Create (once per process) ``zeus_test`` with the serving fixture loaded, or skip."""
    global _ENGINE, _SKIP_REASON
    if _ENGINE is not None:
        return _ENGINE
    if _SKIP_REASON is not None:
        pytest.skip(_SKIP_REASON)
    try:
        _ENGINE = _setup()
    except Exception as exc:  # noqa: BLE001
        _SKIP_REASON = (
            f"Postgres test database '{TEST_DB}' unavailable ({type(exc).__name__}: "
            f"{str(exc).splitlines()[0][:160] if str(exc) else ''}). Start Postgres with "
            "PostGIS + pg_trgm and export POSTGRES_USER/POSTGRES_PASSWORD."
        )
        pytest.skip(_SKIP_REASON)
    return _ENGINE


@pytest.fixture(scope="session")
def serving_engine() -> Engine:
    return get_test_engine()


@pytest.fixture
def serving_conn(serving_engine: Engine) -> Iterator[Connection]:
    """A connection inside a transaction that is always rolled back."""
    with serving_engine.connect() as conn:
        trans = conn.begin()
        try:
            yield conn
        finally:
            trans.rollback()
