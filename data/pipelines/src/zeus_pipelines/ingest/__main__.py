"""Local CLI for ingestion (Dagster is the scheduler; this is for dev/backfills).

    uv run --package zeus-pipelines python -m zeus_pipelines.ingest list
    uv run --package zeus-pipelines python -m zeus_pipelines.ingest run chi_scofflaw
    uv run --package zeus-pipelines python -m zeus_pipelines.ingest run chi_311 \
        --partition 2026-01-01
    uv run --package zeus-pipelines python -m zeus_pipelines.ingest partitions chi_311
    uv run --package zeus-pipelines python -m zeus_pipelines.ingest backfill chi_311 --parallel 4
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from zeus_pipelines.ingest.datasets import DATASETS, get
from zeus_pipelines.ingest.runner import run_dataset, sync_registry
from zeus_pipelines.ingest.windows import initial_partition_keys, month_window


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="zeus_pipelines.ingest")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list datasets")
    sub.add_parser("registry", help="sync raw._zeus_dataset_registry")
    p_parts = sub.add_parser("partitions", help="print initial-window partition keys")
    p_parts.add_argument("key")
    p_run = sub.add_parser("run", help="ingest one dataset")
    p_run.add_argument("key")
    p_run.add_argument("--partition", help="month (YYYY-MM-DD) for partitioned datasets")
    p_bf = sub.add_parser("backfill", help="load every initial-window partition of a dataset")
    p_bf.add_argument("key")
    p_bf.add_argument("--parallel", type=int, default=4)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.cmd == "list":
        for d in DATASETS:
            part = f" partitioned by {d.partitioning.field}" if d.partitioning else ""
            print(f"{d.key:28} {d.portal:12} {d.dataset_id} {d.strategy}{part}")
        return 0
    if args.cmd == "registry":
        sync_registry()
        return 0
    cfg = get(args.key)
    if args.cmd == "partitions":
        print("\n".join(initial_partition_keys(cfg, date.today())))
        return 0
    if args.cmd == "backfill":
        return _backfill(cfg.key, initial_partition_keys(cfg, date.today()), args.parallel)
    if cfg.partitioning and not args.partition:
        parser.error(f"{cfg.key} is partitioned; pass --partition (see `partitions {cfg.key}`)")
    if args.partition:
        window = month_window(cfg, date.fromisoformat(args.partition))
        summary = run_dataset(cfg, window, args.partition)
    else:
        summary = run_dataset(cfg)
    print(json.dumps(summary))
    return 0


def _backfill(key: str, partitions: list[str], parallel: int) -> int:
    """Newest partition first and alone (creates the table), then the rest in parallel.

    Each partition runs in its own process with its own dlt pipeline/state.
    """
    if not partitions:
        print(f"{key} is not partitioned; use `run {key}`", file=sys.stderr)
        return 2
    ordered = sorted(partitions, reverse=True)

    def _one(pk: str) -> int:
        cmd = [sys.executable, "-m", "zeus_pipelines.ingest", "run", key, "--partition", pk]
        return subprocess.call(cmd)  # noqa: S603 - fixed argv, no shell

    failures = [ordered[0]] if _one(ordered[0]) else []
    with ThreadPoolExecutor(max_workers=max(1, parallel)) as pool:
        for pk, rc in zip(ordered[1:], pool.map(_one, ordered[1:]), strict=True):
            if rc:
                failures.append(pk)
    if failures:
        print(f"failed partitions: {failures}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
