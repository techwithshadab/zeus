"""Anonymous Resident identity: signed httpOnly cookie ``zeus_rid`` (30 days, Q14)."""

from __future__ import annotations

import hashlib
import hmac
import uuid

from fastapi import Request, Response

COOKIE = "zeus_rid"
MAX_AGE = 30 * 24 * 3600


def _sign(secret: str, rid: str) -> str:
    return hmac.new(secret.encode(), rid.encode(), hashlib.sha256).hexdigest()[:32]


def encode(secret: str, rid: str) -> str:
    return f"{rid}.{_sign(secret, rid)}"


def decode(secret: str, value: str | None) -> str | None:
    if not value or "." not in value:
        return None
    rid, sig = value.rsplit(".", 1)
    try:
        uuid.UUID(rid)
    except ValueError:
        return None
    return rid if hmac.compare_digest(sig, _sign(secret, rid)) else None


def resident_id(request: Request, response: Response, secret: str, secure: bool) -> str:
    """Return the caller's Resident id, issuing a fresh signed cookie when needed."""
    rid = decode(secret, request.cookies.get(COOKIE))
    if rid is None:
        rid = str(uuid.uuid4())
    response.set_cookie(
        COOKIE,
        encode(secret, rid),
        max_age=MAX_AGE,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    return rid
