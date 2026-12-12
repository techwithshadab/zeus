"""Warehouse connection helpers. Everything comes from the environment.

The pipelines role's connection is ``DATABASE_URL`` (set by compose). dbt's
profile reads ``ZEUS_DB_HOST/PORT/USER/PASSWORD/NAME``; when those are unset
they are derived from ``DATABASE_URL`` so the two never drift.
"""

from __future__ import annotations

import os
from functools import lru_cache
from urllib.parse import unquote, urlsplit

from sqlalchemy import Engine, create_engine
from zeus_core.settings import DatabaseSettings, load

DBT_ENV_KEYS = ("ZEUS_DB_HOST", "ZEUS_DB_PORT", "ZEUS_DB_USER", "ZEUS_DB_PASSWORD", "ZEUS_DB_NAME")


def database_url() -> str:
    return load(DatabaseSettings).database_url.get_secret_value()


def dbt_env_from_url(url: str) -> dict[str, str]:
    parts = urlsplit(url)
    return {
        "ZEUS_DB_HOST": parts.hostname or "localhost",
        "ZEUS_DB_PORT": str(parts.port or 5432),
        "ZEUS_DB_USER": unquote(parts.username or ""),
        "ZEUS_DB_PASSWORD": unquote(parts.password or ""),
        "ZEUS_DB_NAME": (parts.path or "/").lstrip("/") or "zeus",
    }


def ensure_dbt_env() -> None:
    """Populate the dbt profile env vars from DATABASE_URL if they are missing."""
    if all(os.environ.get(k) for k in DBT_ENV_KEYS):
        return
    url = os.environ.get("DATABASE_URL")
    if not url:
        return
    for key, value in dbt_env_from_url(url).items():
        os.environ.setdefault(key, value)


@lru_cache
def engine() -> Engine:
    return create_engine(load(DatabaseSettings).sqlalchemy_url, pool_pre_ping=True)
