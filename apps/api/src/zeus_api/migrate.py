"""`zeus-api-migrate`: apply Alembic migrations (run before the API starts)."""

import os
from pathlib import Path

from alembic import command
from alembic.config import Config


def main() -> None:
    url = os.environ["DATABASE_URL"].replace("postgresql://", "postgresql+psycopg://", 1)
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    print("migrations: at head")


if __name__ == "__main__":
    main()
