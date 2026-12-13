"""Redis Streams job queue between the API and the agent-worker pool.

* Jobs:   XADD ``zeus:turns`` (consumer group ``agent-workers``).
* Events: XADD ``zeus:turn:{turn_id}:events`` (expires after 1h) — the API
  tails this and relays it to the browser as SSE.
* Guards: bounded concurrency (pool size), per-turn timeout, global daily
  spend cap with automatic refusal (architecture §15.2).
* Housekeeping (``housekeeping.py``): crashed-worker recovery of stale turn jobs
  (on start and every ``RECOVERY_INTERVAL_S``) and "Delete my data" jobs from
  ``zeus:deletions`` (Langfuse traces + turn event streams).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import socket
from dataclasses import asdict
from datetime import UTC, datetime

import redis.asyncio as aioredis
from zeus_core.settings import LimitsSettings

from zeus_agent_worker import events, housekeeping
from zeus_agent_worker.orchestrator import Orchestrator, TurnRequest

log = logging.getLogger("zeus.queue")

JOBS = "zeus:turns"
GROUP = "agent-workers"
EVENTS_TTL_S = 3600
RECOVERY_INTERVAL_S = 5 * 60


def events_key(turn_id: str) -> str:
    return f"zeus:turn:{turn_id}:events"


def spend_key(day: datetime | None = None) -> str:
    return f"zeus:spend:{(day or datetime.now(UTC)).strftime('%Y%m%d')}"


async def enqueue(r: aioredis.Redis, req: TurnRequest) -> None:
    """Used by the API."""
    await r.xadd(JOBS, {"job": json.dumps(asdict(req))}, maxlen=10_000, approximate=True)


class Worker:
    def __init__(
        self,
        r: aioredis.Redis,
        orch: Orchestrator,
        limits: LimitsSettings,
        delete_traces: housekeeping.TraceDeleter | None = None,
    ) -> None:
        self._r = r
        self._orch = orch
        self._limits = limits
        self._sem = asyncio.Semaphore(limits.agent_worker_pool_size)
        self._consumer = f"{socket.gethostname()}"
        self._stop = asyncio.Event()
        self._delete_traces = delete_traces

    @property
    def stale_after_ms(self) -> int:
        """A job pending this long belongs to a dead worker (a live one finishes or times out)."""
        return 2 * self._limits.agent_turn_timeout_seconds * 1000

    async def _ensure_group(self) -> None:
        for stream in (JOBS, housekeeping.DELETIONS):
            with contextlib.suppress(aioredis.ResponseError):  # BUSYGROUP = already exists
                await self._r.xgroup_create(stream, GROUP, id="0", mkstream=True)

    async def recover_once(self) -> int:
        """Close stale turn jobs and re-run stale deletion jobs; never raises."""
        n = 0
        try:
            n = await housekeeping.recover_stale_turns(
                self._r, JOBS, GROUP, self._consumer, self.stale_after_ms, events_key
            )
            await housekeeping.recover_stale_deletions(
                self._r, GROUP, self._consumer, self._delete_traces
            )
        except Exception:  # noqa: BLE001 — housekeeping must never take the worker down
            log.warning("stale-job recovery failed", exc_info=True)
        return n

    async def _recovery_loop(self) -> None:
        while not self._stop.is_set():
            await self.recover_once()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop.wait(), RECOVERY_INTERVAL_S)

    async def _deletions_loop(self) -> None:
        while not self._stop.is_set():
            try:
                resp = await self._r.xreadgroup(
                    GROUP, self._consumer, {housekeeping.DELETIONS: ">"}, count=10, block=5000
                )
                for _stream, entries in resp or []:
                    for entry_id, fields in entries:
                        await housekeeping.handle_deletion_entry(
                            self._r, GROUP, entry_id, fields, self._delete_traces
                        )
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.warning("deletion loop error; retrying", exc_info=True)
                await asyncio.sleep(5)

    async def run_forever(self) -> None:
        await self._ensure_group()
        side = [
            asyncio.create_task(self._recovery_loop()),
            asyncio.create_task(self._deletions_loop()),
        ]
        try:
            await self._run_turns()
        finally:
            for t in side:
                t.cancel()
            for t in side:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await t

    async def _run_turns(self) -> None:
        tasks: set[asyncio.Task] = set()
        while not self._stop.is_set():
            free = self._limits.agent_worker_pool_size - (len(tasks))
            if free <= 0:
                await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                tasks = {t for t in tasks if not t.done()}
                continue
            resp = await self._r.xreadgroup(
                GROUP, self._consumer, {JOBS: ">"}, count=free, block=5000
            )
            for _stream, entries in resp or []:
                for entry_id, fields in entries:
                    t = asyncio.create_task(self._handle(entry_id, fields))
                    tasks.add(t)
            tasks = {t for t in tasks if not t.done()}

    def stop(self) -> None:
        self._stop.set()

    async def _emit(self, turn_id: str, ev: events.Event) -> None:
        key = events_key(turn_id)
        await self._r.xadd(key, {"e": ev.to_json()}, maxlen=2000, approximate=True)
        await self._r.expire(key, EVENTS_TTL_S)

    async def _handle(self, entry_id: str, fields: dict) -> None:
        async with self._sem:
            try:
                raw = fields.get(b"job") or fields.get("job")
                req = TurnRequest(**json.loads(raw))
            except (TypeError, ValueError) as exc:
                # A malformed job must not stay pending forever (it would be redelivered/stuck).
                log.error("dropping malformed job %s: %s", entry_id, type(exc).__name__)
                await self._r.xack(JOBS, GROUP, entry_id)
                return
            try:
                spent = float(await self._r.get(spend_key()) or 0)
                if spent >= self._limits.daily_spend_cap_usd:
                    log.warning("daily spend cap reached (%.2f USD); refusing turn", spent)
                    await self._emit(
                        req.turn_id,
                        events.error(
                            "capacity", "Zeus is at capacity right now. Please try again later."
                        ),
                    )
                    await self._emit(
                        req.turn_id, events.done("escalated", "T3", req.message_id, None)
                    )
                    return
                async with asyncio.timeout(self._limits.agent_turn_timeout_seconds):
                    async for ev in self._orch.run(req):
                        await self._emit(req.turn_id, ev)
            except TimeoutError:
                await self._emit(
                    req.turn_id, events.error("timeout", "That took too long. Please try again.")
                )
                await self._emit(req.turn_id, events.done("escalated", "T3", req.message_id, None))
            finally:
                cost = req.usage.get("cost_usd") or 0.0
                if cost:
                    await self._r.incrbyfloat(spend_key(), cost)
                    await self._r.expire(spend_key(), 3 * 86400)
                await self._r.xack(JOBS, GROUP, entry_id)
