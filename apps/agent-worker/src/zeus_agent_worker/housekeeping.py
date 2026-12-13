"""Background housekeeping for the agent-worker (no model calls, never spends money).

* **Crashed-worker recovery** — a turn job claimed by a worker that died is never acked and would
  stay pending forever. :func:`recover_stale_turns` ``XAUTOCLAIM``s jobs idle for longer than
  ``2 × AGENT_TURN_TIMEOUT_SECONDS`` (a live worker always finishes or times out before that) and
  closes them: if the turn's event stream already ends in ``done`` the job is only acked;
  otherwise ``error(code="interrupted")`` + ``done(escalated)`` are emitted so the API relay ends
  cleanly, then the job is acked. The turn is **not** re-run (that could spend twice).
* **"Delete my data" side jobs** (contracts §7) — the API queues
  ``{trace_ids, turn_ids, attempt}`` on ``zeus:deletions``; :func:`process_deletion` deletes the
  turns' event streams and the Langfuse traces (the worker holds the Langfuse keys), with retries.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Callable, Sequence

from zeus_agent_worker import events

log = logging.getLogger("zeus.housekeeping")

DELETIONS = "zeus:deletions"
TRACE_BATCH = 100
DELETE_ATTEMPTS = 5
DELETE_BACKOFF_S = (2, 10, 30, 120)
DELETION_RECLAIM_IDLE_MS = 15 * 60 * 1000  # a deletion job left pending by a dead worker
_TRACE_ID = re.compile(r"^[\w-]{1,128}$")

TraceDeleter = Callable[[Sequence[str]], None]


def _s(v: bytes | str | None) -> str:
    return v.decode() if isinstance(v, bytes) else str(v or "")


def _job(fields: dict) -> dict | None:
    raw = fields.get(b"job") or fields.get("job")
    try:
        job = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return job if isinstance(job, dict) else None


async def _autoclaim(r, stream: str, group: str, consumer: str, min_idle_ms: int):
    """Yield every (entry_id, fields) pending longer than ``min_idle_ms``, claimed for us."""
    start = "0-0"
    while True:
        resp = await r.xautoclaim(stream, group, consumer, min_idle_ms, start_id=start, count=50)
        nxt, claimed = resp[0], resp[1]
        for entry_id, fields in claimed or []:
            if fields is None:  # entry trimmed from the stream while pending
                continue
            yield entry_id, fields
        if _s(nxt) in ("0-0", "") or not claimed:
            return
        start = nxt


# --------------------------------------------------------------------------- recovery
async def recover_stale_turns(
    r, jobs: str, group: str, consumer: str, min_idle_ms: int, events_key: Callable[[str], str]
) -> int:
    """Close turn jobs abandoned by a dead worker. Returns how many jobs were recovered."""
    n = 0
    async for entry_id, fields in _autoclaim(r, jobs, group, consumer, min_idle_ms):
        job = _job(fields)
        turn_id = str((job or {}).get("turn_id") or "")
        if not turn_id:
            log.error("dropping malformed stale job %s", _s(entry_id))
            await r.xack(jobs, group, entry_id)
            continue
        key = events_key(turn_id)
        last = await r.xrevrange(key, count=1)
        finished = False
        for _id, efields in last or []:
            try:
                finished = events.Event.from_json(efields.get(b"e") or efields.get("e")).event == (
                    "done"
                )
            except (TypeError, ValueError, KeyError):
                finished = False
        if not finished:
            for ev in (
                events.error(
                    "interrupted",
                    "Zeus was interrupted while answering. Please ask again.",
                ),
                events.done("escalated", "T3", str(job.get("message_id") or ""), None),
            ):
                await r.xadd(key, {"e": ev.to_json()}, maxlen=2000, approximate=True)
            await r.expire(key, 3600)
            log.warning("recovered interrupted turn job %s", _s(entry_id))
        await r.xack(jobs, group, entry_id)
        n += 1
    return n


# --------------------------------------------------------------------------- deletions
def _chunks(ids: list[str], size: int):
    for i in range(0, len(ids), size):
        yield ids[i : i + size]


async def process_deletion(
    r,
    job: dict,
    delete_traces: TraceDeleter | None,
    *,
    sleep: Callable[[float], object] = asyncio.sleep,
) -> bool:
    """Delete a Resident's turn streams and Langfuse traces. Returns True when everything was
    deleted, False after the last retry failed (the caller acks either way: best effort)."""
    turn_ids = [str(t) for t in job.get("turn_ids") or [] if _TRACE_ID.match(str(t))]
    trace_ids = sorted({str(t) for t in job.get("trace_ids") or [] if _TRACE_ID.match(str(t))})
    if turn_ids:
        try:
            await r.delete(*[f"zeus:turn:{t}:events" for t in turn_ids])
        except Exception:  # noqa: BLE001 — they expire within an hour anyway
            log.warning("could not delete %d turn streams", len(turn_ids))
    if not trace_ids:
        return True
    if delete_traces is None:
        log.warning("Langfuse is off in this worker; %d traces not deleted", len(trace_ids))
        return False
    remaining = list(trace_ids)
    for attempt in range(DELETE_ATTEMPTS):
        failed: list[str] = []
        for batch in _chunks(remaining, TRACE_BATCH):
            try:
                await asyncio.to_thread(delete_traces, batch)
            except Exception as exc:  # noqa: BLE001
                log.warning(
                    "trace deletion failed (attempt %d, %d ids): %s",
                    attempt + 1,
                    len(batch),
                    type(exc).__name__,
                )
                failed.extend(batch)
        if not failed:
            log.info("deleted %d Langfuse traces for a deleted Resident", len(trace_ids))
            return True
        remaining = failed
        if attempt < DELETE_ATTEMPTS - 1:
            await sleep(DELETE_BACKOFF_S[min(attempt, len(DELETE_BACKOFF_S) - 1)])
    log.error("giving up deleting %d Langfuse traces", len(remaining))
    return False


async def handle_deletion_entry(
    r, group: str, entry_id, fields: dict, delete_traces: TraceDeleter | None, **kw
) -> None:
    job = _job(fields)
    try:
        if job is not None:
            await process_deletion(r, job, delete_traces, **kw)
        else:
            log.error("dropping malformed deletion job %s", _s(entry_id))
    finally:
        await r.xack(DELETIONS, group, entry_id)


async def recover_stale_deletions(
    r, group: str, consumer: str, delete_traces: TraceDeleter | None, **kw
) -> int:
    """Deletion jobs left pending by a dead worker are simply processed again (idempotent)."""
    n = 0
    async for entry_id, fields in _autoclaim(
        r, DELETIONS, group, consumer, DELETION_RECLAIM_IDLE_MS
    ):
        await handle_deletion_entry(r, group, entry_id, fields, delete_traces, **kw)
        n += 1
    return n
