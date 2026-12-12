"""SSE relay edge cases: malformed events, idle timeout, client disconnect, Redis failure."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from zeus_api.routes import conversations as conv


def _entry(i, event, data):
    return (f"{i}-0".encode(), {b"e": json.dumps({"event": event, "data": data}).encode()})


class ScriptedRedis:
    """xread returns the scripted batches in order, then nothing."""

    def __init__(self, batches, fail=False):
        self.batches = list(batches)
        self.fail = fail

    async def xread(self, streams, block=None, count=None):
        if self.fail:
            raise ConnectionError("redis down")
        await asyncio.sleep(0)
        if self.batches:
            return [(b"k", self.batches.pop(0))]
        return []


def _request(redis):
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(redis=redis, engine=None)))


@pytest.fixture
def persisted(monkeypatch):
    calls = []

    async def fake_persist(request, message_id, conversation_id, journey, turn):
        calls.append((message_id, "".join(turn.answer), turn.citations, turn.done))

    monkeypatch.setattr(conv, "_persist", fake_persist)
    return calls


async def _collect(gen):
    return [chunk async for chunk in gen]


async def test_relays_events_skips_malformed_and_persists_on_done(persisted):
    bad = (b"2-0", {b"e": b"not json"})
    r = ScriptedRedis(
        [
            [_entry(1, "token", {"text": "Hello "}), bad],
            [
                _entry(3, "token", {"text": "world"}),
                _entry(
                    4, "citation", {"id": "c1", "title": "t", "url": "u", "trust_level": "official"}
                ),
                _entry(5, "done", {"outcome": "resolved", "risk_tier": "T3"}),
            ],
        ]
    )
    out = b"".join(await _collect(conv._relay(_request(r), "t", "m", "c", None)))
    assert out.count(b"event: token") == 2 and b"event: done" in out and b"not json" not in out
    assert persisted == [
        (
            "m",
            "Hello world",
            [{"id": "c1", "title": "t", "url": "u", "trust_level": "official"}],
            {"outcome": "resolved", "risk_tier": "T3"},
        )
    ]


async def test_idle_timeout_ends_with_error_and_done(monkeypatch, persisted):
    monkeypatch.setattr(conv, "SSE_IDLE_TIMEOUT_S", 0.02)
    monkeypatch.setattr(conv, "SSE_POLL_BLOCK_MS", 10)
    chunks = await _collect(conv._relay(_request(ScriptedRedis([])), "t", "m", "c", None))
    out = b"".join(chunks)
    assert b": keep-alive" in out
    assert out.rstrip().endswith(b"}") and b"event: error" in out and b"event: done" in out
    assert persisted == []


async def test_redis_failure_still_ends_with_done(persisted):
    out = b"".join(
        await _collect(conv._relay(_request(ScriptedRedis([], fail=True)), "t", "m", "c", None))
    )
    assert b"event: error" in out and b"event: done" in out


async def test_client_disconnect_keeps_draining_and_persists(persisted):
    r = ScriptedRedis(
        [
            [_entry(1, "token", {"text": "part one, "})],
            [_entry(2, "token", {"text": "part two"})],
            [_entry(3, "done", {"outcome": "resolved", "risk_tier": "T2"})],
        ]
    )
    gen = conv._relay(_request(r), "t", "m", "c", "renter")
    first = await gen.__anext__()
    assert b"part one" in first
    await gen.aclose()  # the browser went away
    await asyncio.gather(*list(conv._BACKGROUND))
    assert persisted and persisted[0][1] == "part one, part two"
