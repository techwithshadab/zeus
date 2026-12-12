"""Filesystem locations (work for a source checkout and for the Docker image)."""

import os
from pathlib import Path


def dbt_project_dir() -> Path:
    """dbt project location: env override, the source checkout, or the image layout."""
    candidates = [
        os.environ.get("ZEUS_DBT_PROJECT_DIR"),
        Path(__file__).resolve().parents[2] / "dbt_project",  # src checkout (editable install)
        Path.cwd() / "dbt_project",  # workspace working_directory (/app/data/pipelines)
        "/app/data/pipelines/dbt_project",  # Docker image (non-editable install)
    ]
    for c in candidates:
        if c and (Path(c) / "dbt_project.yml").is_file():
            return Path(c)
    raise FileNotFoundError("dbt project not found; set ZEUS_DBT_PROJECT_DIR")
