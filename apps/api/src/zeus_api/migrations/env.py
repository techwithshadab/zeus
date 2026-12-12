"""Alembic environment — Alembic owns schemas app/platform/ops (architecture §15.6)."""

from alembic import context
from sqlalchemy import create_engine, pool

config = context.config
url = config.get_main_option("sqlalchemy.url")


def run_migrations_online() -> None:
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as conn:
        context.configure(connection=conn, version_table_schema="app")
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
