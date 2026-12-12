"""Run dbt against the Zeus project with the profile env derived from DATABASE_URL.

    uv run --package zeus-pipelines python -m zeus_pipelines.dbt_cli build
    uv run --package zeus-pipelines python -m zeus_pipelines.dbt_cli build --select serving
"""

import sys

from dbt.cli.main import dbtRunner

from zeus_pipelines.db import ensure_dbt_env
from zeus_pipelines.paths import dbt_project_dir


def main(argv: list[str] | None = None) -> int:
    ensure_dbt_env()
    project = str(dbt_project_dir())
    args = list(sys.argv[1:] if argv is None else argv) or ["build"]
    args += ["--project-dir", project, "--profiles-dir", project]
    result = dbtRunner().invoke(args)
    return 0 if result.success else 1


if __name__ == "__main__":
    sys.exit(main())
