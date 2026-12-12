"""Conversation endpoints (docs/contracts.md §4): create, send (SSE), feedback, report."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from zeus_api import identity

router = APIRouter(prefix="/v1", tags=["conversations"])
log = logging.getLogger("zeus.api.conversations")

JOBS = "zeus:turns"
TURNS_PER_MINUTE_PER_RESIDENT = 10
TURNS_PER_MINUTE_PER_IP = 30
SSE_IDLE_TIMEOUT_S = 120


class NewConversation(BaseModel):
    journey: Literal["buyer", "renter", "landlord", "homeowner"] | None = None


class NewMessage(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    address_id: str | None = Field(default=None, max_length=64)


class Feedback(BaseModel):
    rating: Literal["up", "down"]
    comment: str | None = Field(default=None, max_length=2000)


class Report(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)


def _cfg(request: Request):
    return request.app.state.config


async def _resident(request: Request, response: Response) -> str:
    cfg = _cfg(request)
    rid = identity.resident_id(
        request, response, cfg.security.app_secret_key.get_secret_value(), cfg.runtime.is_production
    )
    async with request.app.state.engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO app.residents (id) VALUES (:id) "
                "ON CONFLICT (id) DO UPDATE SET last_seen_at = now()"
            ),
            {"id": rid},
        )
    return rid


async def _rate_limit(request: Request, rid: str) -> None:
    r = request.app.state.redis
    ip = request.client.host if request.client else "unknown"
    for key, limit in (
        (f"zeus:rl:rid:{rid}", TURNS_PER_MINUTE_PER_RESIDENT),
        (f"zeus:rl:ip:{ip}", TURNS_PER_MINUTE_PER_IP),
    ):
        n = await r.incr(key)
        if n == 1:
            await r.expire(key, 60)
        if n > limit:
            raise HTTPException(429, "Too many requests. Please wait a minute and try again.")


@router.post("/conversations")
async def create_conversation(body: NewConversation, request: Request, response: Response):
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
                    "SELECT role, text FROM app.messages WHERE conversation_id = :id "
                    "ORDER BY created_at DESC LIMIT 8"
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
        "history": [{"role": h.role, "text": h.text} for h in reversed(history)],
    }
    await request.app.state.redis.xadd(
        JOBS, {"job": json.dumps(job)}, maxlen=10_000, approximate=True
    )

    stream = _relay(request, turn_id, message_id, str(conversation_id), conv.journey)
    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    resp = StreamingResponse(stream, media_type="text/event-stream", headers=headers)
    for k, v in response.headers.items():
        if k.lower() == "set-cookie":
            resp.headers.append(k, v)
    return resp


async def _relay(
    request: Request, turn_id: str, message_id: str, conversation_id: str, journey: str | None
) -> AsyncIterator[bytes]:
    """Tail the worker's event stream and re-emit it as SSE; persist the answer on `done`."""
    r = request.app.state.redis
    key = f"zeus:turn:{turn_id}:events"
    last_id = "0"
    answer: list[str] = []
    citations: list[dict] = []
    idle = 0.0
    while idle < SSE_IDLE_TIMEOUT_S:
        resp = await r.xread({key: last_id}, block=10_000, count=100)
        if not resp:
            idle += 10
            yield b": keep-alive\n\n"
            continue
        idle = 0.0
        for _key, entries in resp:
            for entry_id, fields in entries:
                last_id = entry_id
                ev = json.loads(fields.get(b"e") or fields.get("e"))
                name, data = ev["event"], ev["data"]
                if name == "token":
                    answer.append(data["text"])
                elif name == "citation":
                    citations.append(data)
                elif name == "emergency":
                    answer.append(data.get("message", ""))
                yield f"event: {name}\ndata: {json.dumps(data)}\n\n".encode()
                if name == "done":
                    await _persist(
                        request, message_id, conversation_id, journey, answer, citations, data
                    )
                    return
    yield b'event: error\ndata: {"code":"timeout","message":"No response. Please try again."}\n\n'


async def _persist(request, message_id, conversation_id, journey, answer, citations, done):
    try:
        async with request.app.state.engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO app.messages (id, conversation_id, role, text, journey, outcome, "
                    "risk_tier, trace_id) VALUES (:id, :cid, 'assistant', :text, :journey, "
                    ":outcome, :tier, :trace)"
                ),
                {
                    "id": message_id,
                    "cid": conversation_id,
                    "text": "".join(answer),
                    "journey": journey,
                    "outcome": done.get("outcome"),
                    "tier": done.get("risk_tier"),
                    "trace": done.get("trace_id"),
                },
            )
            for c in citations:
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
