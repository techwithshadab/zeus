"""Crashed-worker recovery (XAUTOCLAIM) and "Delete my data" jobs, with an in-memory fake Redis
that implements just the stream commands the worker uses."""

from __future__ import annotations

import json

from zeus_agent_worker import housekeeping
from zeus_agent_worker.events import Event, done, token
from zeus_agent_worker.queue import GROUP, JOBS, Worker, events_key
from zeus_agent_worker.tracing import Tracer
from zeus_core.settings import LangfuseSettings, LimitsSettings


class FakeStreams:
    """Streams + one consumer group's pending-entries list (PEL) with idle times in ms."""

    def __init__(self) -> None:
        self.streams: dict[str, list[tuple[str, dict]]] = {}
        self.pending: dict[str, dict[str, int]] = {}  # stream -> {entry_id: idle_ms}
        self.owner: dict[tuple[str, str], str] = {}
        self.acked: list[tuple[str, str]] = []
        self.deleted: list[str] = []
        self.expired: dict[str, int] = {}
        self._seq = 0

    # -- helpers for tests
    def add_pending(self, stream: str, fields: dict, idle_ms: int, owner: str = "dead") -> str:
        eid = self._id()
        self.streams.setdefault(stream, []).append((eid, fields))
        self.pending.setdefault(stream, {})[eid] = idle_ms
        self.owner[(stream, eid)] = owner
        return eid

    def events(self, key: str) -> list[Event]:
        return [Event.from_json(f["e"]) for _, f in self.streams.get(key, [])]

    def _id(self) -> str:
        self._seq += 1
        return f"{self._seq}-0"

    # -- redis API
    async def xadd(self, key, fields, maxlen=None, approximate=True):
        eid = self._id()
        self.streams.setdefault(key, []).append((eid, dict(fields)))
        return eid

    async def expire(self, key, ttl):
        self.expired[key] = ttl
        return True

    async def xrevrange(self, key, max="+", min="-", count=None):  # noqa: A002
        items = list(reversed(self.streams.get(key, [])))
        return items[:count] if count else items

    async def xack(self, stream, group, *ids):
        for i in ids:
            self.pending.get(stream, {}).pop(i, None)
            self.acked.append((stream, i))
        return len(ids)

    async def delete(self, *keys):
        for k in keys:
            self.deleted.append(k)
            self.streams.pop(k, None)
        return len(keys)

    async def xautoclaim(
        self, name, groupname, consumername, min_idle_time, start_id="0-0", count=None
    ):
        pel = self.pending.get(name, {})
        entries = dict(self.streams.get(name, []))
        claimed = []
        for eid, idle in sorted(pel.items(), key=lambda kv: int(kv[0].split("-")[0])):
            if int(eid.split("-")[0]) < int(str(start_id).split("-")[0]):
                continue
            if idle >= min_idle_time:
                pel[eid] = 0  # claiming resets the idle time
                self.owner[(name, eid)] = consumername
                claimed.append((eid, entries.get(eid)))
        return ["0-0", claimed, []]


def _job(turn_id="t1", message_id="m1") -> dict:
    return {
        "job": json.dumps(
            {"turn_id": turn_id, "message_id": message_id, "conversation_id": "c", "text": "q"}
        )
    }


def _worker(r, deleter=None) -> Worker:
    return Worker(r, orch=None, limits=LimitsSettings(), delete_traces=deleter)


# --------------------------------------------------------------------------- recovery
async def test_stale_job_without_done_gets_interrupted_error_and_is_acked():
    r = FakeStreams()
    w = _worker(r)
    eid = r.add_pending(JOBS, _job(), idle_ms=w.stale_after_ms + 1)
    await r.xadd(events_key("t1"), {"e": token("partial").to_json()})
    n = await w.recover_once()
    assert n == 1 and (JOBS, eid) in r.acked
    evs = r.events(events_key("t1"))
    assert [e.event for e in evs] == ["token", "error", "done"]
    assert evs[1].data["code"] == "interrupted"
    assert evs[2].data["outcome"] == "escalated" and evs[2].data["message_id"] == "m1"
    assert r.expired[events_key("t1")] == 3600


async def test_stale_job_whose_turn_already_finished_is_only_acked():
    r = FakeStreams()
    w = _worker(r)
    eid = r.add_pending(JOBS, _job(), idle_ms=w.stale_after_ms + 1)
    await r.xadd(events_key("t1"), {"e": done("resolved", "T3", "m1", "tr").to_json()})
    await w.recover_once()
    assert (JOBS, eid) in r.acked
    assert [e.event for e in r.events(events_key("t1"))] == ["done"]  # nothing re-emitted


async def test_recent_pending_job_is_left_alone_and_never_rerun():
    r = FakeStreams()
    w = _worker(r)  # orch=None: re-running the turn would crash the test
    assert w.stale_after_ms == 2 * LimitsSettings().agent_turn_timeout_seconds * 1000
    eid = r.add_pending(JOBS, _job(), idle_ms=w.stale_after_ms - 1000)
    assert await w.recover_once() == 0
    assert eid in r.pending[JOBS] and events_key("t1") not in r.streams


async def test_stale_malformed_job_is_acked():
    r = FakeStreams()
    w = _worker(r)
    eid = r.add_pending(JOBS, {"job": "{nope"}, idle_ms=w.stale_after_ms + 1)
    await w.recover_once()
    assert (JOBS, eid) in r.acked


async def test_recovery_never_raises():
    class Broken(FakeStreams):
        async def xautoclaim(self, *a, **k):
            raise ConnectionError("redis down")

    assert await _worker(Broken()).recover_once() == 0


# --------------------------------------------------------------------------- deletions
class FakeLangfuse:
    def __init__(self, fail_times=0):
        self.fail_times = fail_times
        self.calls: list[list[str]] = []
        trace = type("T", (), {"delete_multiple": self._delete})()
        self.api = type("A", (), {"trace": trace})()

    def _delete(self, *, trace_ids):
        self.calls.append(list(trace_ids))
        if self.fail_times > 0:
            self.fail_times -= 1
            raise RuntimeError("503")


def _tracer(lf) -> Tracer:
    return Tracer(LangfuseSettings(langfuse_enabled=False), client=lf)


async def _no_sleep(_s):
    return None


async def test_deletion_job_deletes_traces_and_turn_streams():
    r = FakeStreams()
    lf = FakeLangfuse()
    await r.xadd(events_key("t9"), {"e": token("x").to_json()})
    eid = r.add_pending(
        housekeeping.DELETIONS,
        {"job": json.dumps({"trace_ids": ["b", "a", "a"], "turn_ids": ["t9"], "attempt": 0})},
        idle_ms=0,
    )
    fields = dict(r.streams[housekeeping.DELETIONS])[eid]
    await housekeeping.handle_deletion_entry(r, GROUP, eid, fields, _tracer(lf).delete_traces)
    assert lf.calls == [["a", "b"]]
    assert events_key("t9") in r.deleted
    assert (housekeeping.DELETIONS, eid) in r.acked


async def test_trace_deletion_retries_then_succeeds():
    lf = FakeLangfuse(fail_times=2)
    ok = await housekeeping.process_deletion(
        FakeStreams(), {"trace_ids": ["a"]}, _tracer(lf).delete_traces, sleep=_no_sleep
    )
    assert ok and len(lf.calls) == 3


async def test_trace_deletion_gives_up_after_bounded_retries():
    lf = FakeLangfuse(fail_times=99)
    ok = await housekeeping.process_deletion(
        FakeStreams(), {"trace_ids": ["a"]}, _tracer(lf).delete_traces, sleep=_no_sleep
    )
    assert not ok and len(lf.calls) == housekeeping.DELETE_ATTEMPTS


async def test_trace_ids_are_batched_and_validated():
    lf = FakeLangfuse()
    ids = [f"{i:032x}" for i in range(250)] + ["bad id; drop"]
    await housekeeping.process_deletion(
        FakeStreams(), {"trace_ids": ids}, _tracer(lf).delete_traces
    )
    assert [len(c) for c in lf.calls] == [100, 100, 50]
    assert all("bad id; drop" not in c for c in lf.calls)


async def test_deletion_without_langfuse_still_acks():
    r = FakeStreams()
    eid = r.add_pending(
        housekeeping.DELETIONS, {"job": json.dumps({"trace_ids": ["a"]})}, idle_ms=0
    )
    fields = dict(r.streams[housekeeping.DELETIONS])[eid]
    await housekeeping.handle_deletion_entry(r, GROUP, eid, fields, None)
    assert (housekeeping.DELETIONS, eid) in r.acked


async def test_stale_deletion_job_is_processed_again():
    r = FakeStreams()
    lf = FakeLangfuse()
    eid = r.add_pending(
        housekeeping.DELETIONS,
        {"job": json.dumps({"trace_ids": ["a"]})},
        idle_ms=housekeeping.DELETION_RECLAIM_IDLE_MS + 1,
    )
    await _worker(r, _tracer(lf).delete_traces).recover_once()
    assert lf.calls == [["a"]] and (housekeeping.DELETIONS, eid) in r.acked


def test_tracer_delete_requires_langfuse():
    import pytest

    t = Tracer(LangfuseSettings(langfuse_enabled=False))
    assert not t.active
    with pytest.raises(RuntimeError):
        t.delete_traces(["a"])
