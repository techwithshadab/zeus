"""Conversation endpoints (docs/contracts.md §4, §7): create, send (SSE), feedback, report,
and "Delete my data" (``DELETE /v1/me``)."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import logging
import os
import uuid
from collections.abc import AsyncIterator
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from zeus_core.settings import Environment

from zeus_api import identity

router = APIRouter(prefix="/v1", tags=["conversations"])
log = logging.getLogger("zeus.api.conversations")

JOBS = "zeus:turns"
# "Delete my data" side jobs for the agent-worker (it holds the Langfuse keys; the API does not).
DELETIONS = "zeus:deletions"
TURNS_TTL_S = 3600  # = the worker's event-stream TTL (zeus:turn:{id}:events)
MODULES = ("housing", "city_hall", "main_street", "ready_for_anything", "out_of_scope")
JOURNEYS = ("buyer", "renter", "landlord", "homeowner")
TURNS_PER_MINUTE_PER_RESIDENT = 10
TURNS_PER_MINUTE_PER_IP = 30
WRITES_PER_MINUTE_PER_IP = 60  # conversation creation, feedback, reports, deletes
# Must exceed AGENT_TURN_TIMEOUT_SECONDS (default 120) so a slow T2 turn is not cut off
# by the relay before the worker's own timeout event arrives.
SSE_IDLE_TIMEOUT_S = 180
SSE_POLL_BLOCK_MS = 10_000
DRAIN_AFTER_DISCONNECT_S = 300  # keep persisting a turn after the browser goes away


class NewConversation(BaseModel):
    journey: Literal["buyer", "renter", "landlord", "homeowner"] | None = None


class NewMessage(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    address_id: str | None = Field(default=None, max_length=64, pattern=r"^[\w.:-]+$")


class Feedback(BaseModel):
    rating: Literal["up", "down"]
    comment: str | None = Field(default=None, max_length=2000)


class Report(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)


def _cfg(request: Request):
    return request.app.state.config


def _secret(request: Request) -> str:
    return _cfg(request).security.app_secret_key.get_secret_value()


def _secure_cookies(request: Request) -> bool:
    # Secure everywhere except local http development (staging is served over https too).
    return _cfg(request).runtime.zeus_env is not Environment.LOCAL


def client_ip(request: Request) -> str:
    """Caller IP for rate limiting.

    Behind the frontend proxy every request comes from the proxy's address, so when the request
    carries a valid proxy token we use the *last* X-Forwarded-For hop (the one the proxy's own
    upstream appended; earlier hops are client-controlled).
    """
    token = os.environ.get("ZEUS_PROXY_TOKEN", "")
    fwd = request.headers.get("x-forwarded-for", "")
    if token and fwd:
        got = request.headers.get("x-zeus-proxy-token", "")
        if hmac.compare_digest(got.encode(), token.encode()):
            hop = fwd.split(",")[-1].strip()
            if hop:
                return hop[:64]
    return request.client.host if request.client else "unknown"


def resident_hash(secret: str, rid: str) -> str:
    """Keyed, one-way pseudonym of a Resident id for content-free audit entries."""
    return hmac.new(secret.encode(), f"audit:{rid}".encode(), hashlib.sha256).hexdigest()


async def _resident(request: Request, response: Response) -> str:
    rid = identity.resident_id(request, response, _secret(request), _secure_cookies(request))
    async with request.app.state.engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO app.residents (id) VALUES (:id) "
                "ON CONFLICT (id) DO UPDATE SET last_seen_at = now()"
            ),
            {"id": rid},
        )
    return rid


async def _hit(request: Request, key: str, limit: int) -> None:
    r = request.app.state.redis
    n = await r.incr(key)
    if n == 1:
        await r.expire(key, 60)
    if n > limit:
        raise HTTPException(429, "Too many requests. Please wait a minute and try again.")


async def _rate_limit(request: Request, rid: str) -> None:
    await _hit(request, f"zeus:rl:rid:{rid}", TURNS_PER_MINUTE_PER_RESIDENT)
    await _hit(request, f"zeus:rl:ip:{client_ip(request)}", TURNS_PER_MINUTE_PER_IP)


async def _write_limit(request: Request) -> None:
    await _hit(request, f"zeus:rl:w:{client_ip(request)}", WRITES_PER_MINUTE_PER_IP)


@router.post("/conversations")
async def create_conversation(body: NewConversation, request: Request, response: Response):
    await _write_limit(request)
    rid = await _resident(request, response)
    async with request.app.state.engine.begin() as conn:
        cid = (
            await conn.execute(
                text(
                    "INSERT INTO app.conversations (resident_id, journey) "
                    "VALUES (:rid, :journey) RETURNING id"
                ),
                {"rid": rid, "journey": body.journey},
            )
        ).scalar_one()
    return {"conversation_id": str(cid)}


@router.post("/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: uuid.UUID, body: NewMessage, request: Request, response: Response
):
    rid = await _resident(request, response)
    await _rate_limit(request, rid)
    engine = request.app.state.engine
    async with engine.begin() as conn:
        conv = (
            await conn.execute(
                text("SELECT journey FROM app.conversations WHERE id = :id AND resident_id = :rid"),
                {"id": str(conversation_id), "rid": rid},
            )
        ).first()
        if conv is None:
            raise HTTPException(404, "Conversation not found.")
        history = (
            await conn.execute(
                text(
                    "SELECT role, text, module, journey FROM app.messages "
                    "WHERE conversation_id = :id ORDER BY created_at DESC LIMIT 8"
                ),
                {"id": str(conversation_id)},
            )
        ).all()
        await conn.execute(
            text(
                "INSERT INTO app.messages (id, conversation_id, role, text, journey) "
                "VALUES (:id, :cid, 'resident', :text, :journey)"
            ),
            {
                "id": str(uuid.uuid4()),
                "cid": str(conversation_id),
                "text": body.text,
                "journey": conv.journey,
            },
        )

    turn_id = str(uuid.uuid4())
    message_id = str(uuid.uuid4())
    job = {
        "turn_id": turn_id,
        "conversation_id": str(conversation_id),
        "message_id": message_id,
        "text": body.text,
        "journey": conv.journey,
        "address_id": body.address_id,
        "history": [_history_turn(h) for h in reversed(history)],
    }
    r = request.app.state.redis
    await r.xadd(JOBS, {"job": json.dumps(job)}, maxlen=10_000, approximate=True)
    # Remember this Resident's live turn streams so "Delete my data" can remove them too.
    with contextlib.suppress(Exception):
        await r.sadd(_turns_key(rid), turn_id)
        await r.expire(_turns_key(rid), TURNS_TTL_S)

    stream = _relay(request, turn_id, message_id, str(conversation_id), conv.journey)
    headers = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}
    resp = StreamingResponse(stream, media_type="text/event-stream", headers=headers)
    for k, v in response.headers.items():
        if k.lower() == "set-cookie":
            resp.headers.append(k, v)
    return resp


def _turns_key(rid: str) -> str:
    return f"zeus:rid:{rid}:turns"


def _history_turn(h) -> dict:
    """One earlier turn for the worker; assistant turns carry the Module/Journey that answered
    them so the Concierge can keep a follow-up in the same place."""
    turn: dict = {"role": h.role, "text": h.text}
    if h.role == "assistant" and h.module in MODULES:
        turn["module"] = h.module
        turn["journey"] = h.journey if h.journey in JOURNEYS else None
    return turn


def _sse(name: str, data: dict) -> bytes:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n".encode()


class _Turn:
    """Accumulates one turn's answer and citations from the worker's event stream."""

    def __init__(self) -> None:
        self.last_id: bytes | str = "0"
        self.answer: list[str] = []
        self.citations: list[dict] = []
        self.done: dict | None = None

    def take(self, fields: dict) -> tuple[str, dict] | None:
        raw = fields.get(b"e") or fields.get("e")
        try:
            ev = json.loads(raw)
            name, data = str(ev["event"]), ev["data"]
        except (TypeError, ValueError, KeyError):
            log.warning("dropping malformed turn event")
            return None
        if not isinstance(data, dict):
            return None
        if name == "token":
            self.answer.append(str(data.get("text", "")))
        elif name == "citation":
            self.citations.append(data)
        elif name == "emergency":
            self.answer.append(str(data.get("message", "")))
        elif name == "done":
            self.done = data
        return name, data


async def _relay(
    request: Request, turn_id: str, message_id: str, conversation_id: str, journey: str | None
) -> AsyncIterator[bytes]:
    """Tail the worker's event stream and re-emit it as SSE; persist the answer on `done`.

    If the browser disconnects mid-turn, a background task keeps tailing so the answer is still
    saved to the conversation. Every stream ends with a `done` event, even on errors.
    """
    r = request.app.state.redis
    key = f"zeus:turn:{turn_id}:events"
    turn = _Turn()
    finished = False
    idle = 0.0
    try:
        while idle < SSE_IDLE_TIMEOUT_S:
            try:
                resp = await r.xread({key: turn.last_id}, block=SSE_POLL_BLOCK_MS, count=100)
            except Exception:  # noqa: BLE001 — Redis hiccup: end the stream cleanly
                log.exception("relay read failed turn_id=%s", turn_id)
                break
            if not resp:
                idle += SSE_POLL_BLOCK_MS / 1000
                yield b": keep-alive\n\n"
                continue
            idle = 0.0
            for _key, entries in resp:
                for entry_id, fields in entries:
                    turn.last_id = entry_id
                    got = turn.take(fields)
                    if got is None:
                        continue
                    yield _sse(*got)
                    if turn.done is not None:
                        finished = True
                        await _persist(request, message_id, conversation_id, journey, turn)
                        return
        finished = True
        yield _sse("error", {"code": "timeout", "message": "No response. Please try again."})
        yield _sse(
            "done",
            {"outcome": "escalated", "risk_tier": "T3", "message_id": message_id, "trace_id": None},
        )
    finally:
        if not finished:
            # Client went away: finish reading and persisting in the background.
            task = asyncio.create_task(
                _drain(request, key, message_id, conversation_id, journey, turn)
            )
            _BACKGROUND.add(task)
            task.add_done_callback(_BACKGROUND.discard)


_BACKGROUND: set[asyncio.Task] = set()


async def _drain(request, key, message_id, conversation_id, journey, turn: _Turn) -> None:
    r = request.app.state.redis
    with contextlib.suppress(Exception):
        async with asyncio.timeout(DRAIN_AFTER_DISCONNECT_S):
            while turn.done is None:
                resp = await r.xread({key: turn.last_id}, block=SSE_POLL_BLOCK_MS, count=100)
                for _key, entries in resp or []:
                    for entry_id, fields in entries:
                        turn.last_id = entry_id
                        turn.take(fields)
            await _persist(request, message_id, conversation_id, journey, turn)


async def _persist(request, message_id, conversation_id, journey, turn: _Turn) -> None:
    done = turn.done or {}
    try:
        async with request.app.state.engine.begin() as conn:
            # The conversation may have been deleted ("Delete my data") while the turn ran.
            exists = (
                await conn.execute(
                    text("SELECT 1 FROM app.conversations WHERE id = :id"), {"id": conversation_id}
                )
            ).first()
            if not exists:
                return
            await conn.execute(
                text(
                    "INSERT INTO app.messages (id, conversation_id, role, text, module, journey, "
                    "outcome, risk_tier, trace_id) VALUES (:id, :cid, 'assistant', :text, "
                    ":module, :journey, :outcome, :tier, :trace) ON CONFLICT (id) DO NOTHING"
                ),
                {
                    "id": message_id,
                    "cid": conversation_id,
                    "text": "".join(turn.answer),
                    # The routed Module/Journey (done event) when routing happened, else the
                    # conversation's journey hint.
                    "module": done.get("module") if done.get("module") in MODULES else None,
                    "journey": done.get("journey")
                    if done.get("journey") in JOURNEYS
                    else (None if done.get("module") in MODULES else journey),
                    "outcome": done.get("outcome")
                    if done.get("outcome") in ("resolved", "escalated", "emergency")
                    else None,
                    "tier": done.get("risk_tier")
                    if done.get("risk_tier") in ("T1", "T2", "T3")
                    else None,
                    "trace": done.get("trace_id"),
                },
            )
            for c in turn.citations:
                await conn.execute(
                    text(
                        "INSERT INTO app.message_citations (message_id, citation_id, title, url, "
                        "trust_level, as_of) VALUES (:m, :cid, :title, :url, :trust, :as_of) "
                        "ON CONFLICT DO NOTHING"
                    ),
                    {
                        "m": message_id,
                        "cid": c["id"],
                        "title": c["title"],
                        "url": c["url"],
                        "trust": c["trust_level"],
                        "as_of": c.get("as_of"),
                    },
                )
    except Exception:  # noqa: BLE001 — never break the Resident's stream on a persistence error
        log.exception("failed to persist assistant message %s", message_id)


async def _owned_message(request: Request, message_id: uuid.UUID, rid: str) -> None:
    async with request.app.state.engine.connect() as conn:
        ok = (
            await conn.execute(
                text(
                    "SELECT 1 FROM app.messages m JOIN app.conversations c "
                    "ON c.id = m.conversation_id WHERE m.id = :m AND c.resident_id = :rid "
                    "AND m.role = 'assistant'"
                ),
                {"m": str(message_id), "rid": rid},
            )
        ).first()
    if not ok:
        raise HTTPException(404, "Message not found.")


@router.post("/messages/{message_id}/feedback")
async def feedback(message_id: uuid.UUID, body: Feedback, request: Request, response: Response):
    await _write_limit(request)
    rid = await _resident(request, response)
    await _owned_message(request, message_id, rid)
    async with request.app.state.engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO app.feedback (message_id, resident_id, rating, comment) "
                "VALUES (:m, :rid, :rating, :comment) ON CONFLICT (message_id, resident_id) "
                "DO UPDATE SET rating = EXCLUDED.rating, comment = EXCLUDED.comment"
            ),
            {"m": str(message_id), "rid": rid, "rating": body.rating, "comment": body.comment},
        )
    return {"ok": True}


@router.post("/messages/{message_id}/report")
async def report(message_id: uuid.UUID, body: Report, request: Request, response: Response):
    await _write_limit(request)
    rid = await _resident(request, response)
    await _owned_message(request, message_id, rid)
    async with request.app.state.engine.begin() as conn:
        rep = (
            await conn.execute(
                text(
                    "INSERT INTO app.wrong_answer_reports (message_id, resident_id, reason) "
                    "VALUES (:m, :rid, :reason) RETURNING id"
                ),
                {"m": str(message_id), "rid": rid, "reason": body.reason},
            )
        ).scalar_one()
    return {"report_id": str(rep), "status": "open"}


async def _purge_side_data(r, rid: str, trace_ids: list[str]) -> None:
    """Best effort, never blocks the 204: drop the Resident's Redis keys and live turn streams
    now, and queue their Langfuse traces for deletion by the agent-worker (which retries)."""
    with contextlib.suppress(Exception):  # the rate-limit key expires within a minute anyway
        await r.delete(f"zeus:rl:rid:{rid}")
    turn_ids: list[str] = []
    with contextlib.suppress(Exception):  # the streams expire within an hour anyway
        turn_ids = [
            t.decode() if isinstance(t, bytes) else str(t)
            for t in await r.smembers(_turns_key(rid))
        ]
        keys = [f"zeus:turn:{t}:events" for t in turn_ids]
        await r.delete(*keys, _turns_key(rid))
    if trace_ids or turn_ids:
        try:
            # Content-free job: only opaque ids (turn streams are re-deleted by the worker, in
            # case a turn still running writes to its stream after this request).
            await r.xadd(
                DELETIONS,
                {"job": json.dumps({"trace_ids": trace_ids, "turn_ids": turn_ids, "attempt": 0})},
                maxlen=10_000,
                approximate=True,
            )
        except Exception:  # noqa: BLE001
            log.warning("could not queue trace deletion (%d traces)", len(trace_ids))


@router.delete("/me", status_code=204)
async def delete_me(request: Request) -> Response:
    """ "Delete my data" (contracts §7): cascade-delete this Resident, clear the cookie.

    Idempotent: a missing, invalid or unknown cookie also gets 204. Never creates a Resident.
    The audit entry is content-free: a keyed hash of the Resident id and a timestamp.
    """
    await _write_limit(request)
    secret = _secret(request)
    rid = identity.decode(secret, request.cookies.get(identity.COOKIE))
    if rid is not None:
        async with request.app.state.engine.begin() as conn:
            # Collected before the cascade: the Langfuse traces of this Resident's turns.
            trace_ids = [
                row.trace_id
                for row in (
                    await conn.execute(
                        text(
                            "SELECT DISTINCT m.trace_id FROM app.messages m "
                            "JOIN app.conversations c ON c.id = m.conversation_id "
                            "WHERE c.resident_id = :id AND m.trace_id IS NOT NULL"
                        ),
                        {"id": rid},
                    )
                ).all()
            ]
            deleted = (
                await conn.execute(
                    text("DELETE FROM app.residents WHERE id = :id RETURNING id"), {"id": rid}
                )
            ).first()
            if deleted:
                await conn.execute(
                    text(
                        "INSERT INTO app.audit_log (event, resident_hash) "
                        "VALUES ('resident_deleted', :h)"
                    ),
                    {"h": resident_hash(secret, rid)},
                )
        await _purge_side_data(request.app.state.redis, rid, trace_ids)
    resp = Response(status_code=204)
    resp.delete_cookie(
        identity.COOKIE,
        path="/",
        secure=_secure_cookies(request),
        httponly=True,
        samesite="lax",
    )
    return resp
