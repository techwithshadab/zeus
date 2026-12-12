"""Time windows for partitioned datasets (pure functions)."""

from __future__ import annotations

from datetime import date

from zeus_pipelines.ingest.datasets import DatasetConfig
from zeus_pipelines.ingest.socrata import TimeWindow


def month_start(d: date) -> date:
    return d.replace(day=1)


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    return date(d.year + y, m + 1, 1)


def initial_window_start(cfg: DatasetConfig, today: date) -> date | None:
    """First day of the initial load window (None = full history)."""
    p = cfg.partitioning
    if p is None:
        return None
    if p.align_to_year:
        start = date(today.year - p.initial_months // 12, 1, 1)
    else:
        start = add_months(month_start(today), -p.initial_months)
    return max(start, p.start)


def month_window(cfg: DatasetConfig, partition_start: date) -> TimeWindow:
    assert cfg.partitioning is not None, f"{cfg.key} is not partitioned"
    start = month_start(partition_start)
    return TimeWindow(cfg.partitioning.field, start, add_months(start, 1))


def initial_partition_keys(cfg: DatasetConfig, today: date) -> list[str]:
    """Monthly partition keys (YYYY-MM-DD) covering the initial window up to today."""
    start = initial_window_start(cfg, today)
    if start is None:
        return []
    keys, cur, last = [], start, month_start(today)
    while cur <= last:
        keys.append(cur.isoformat())
        cur = add_months(cur, 1)
    return keys
