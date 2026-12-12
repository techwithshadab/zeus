"""DELETE /v1/me ("Delete my data", contracts §7) + conversation-route hardening.

The cascade test runs Alembic against a throwaway ``zeus_api_test`` database and skips when no
Postgres admin credentials are available (same convention as zeus_data.testing).
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from zeus_api import identity
from zeus_api.main import create_app
from zeus_api.routes.conversations import client_ip, resident_hash

SECRET = "a" * 40
TEST_DB = "zeus_api_test"


class FakeRedis:
    def __init__(self) -> None:
        self.kv: dict[str, int] = {}
        self.deleted: list[str] = []

    async def incr(self, key):
        self.kv[key] = self.kv.get(key, 0) + 1
        return self.kv[key]

    async def expire(self, key, ttl):
        return True

    async def delete(self, key):
        self.deleted.append(key)
        self.kv.pop(key, None)

    async def aclose(self):
        return None


def _env(monkeypatch, db_url="postgresql://u:p@localhost:1/x"):
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("REDIS_URL", "redis://localhost:1/0")
    monkeypatch.setenv("APP_SECRET_KEY", SECRET)
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "b" * 40)
    monkeypatch.setenv("ZEUS_ENV", "local")


def test_delete_without_cookie_is_idempotent_204_and_clears_cookie(monkeypatch):
    _env(monkeypatch)
    with TestClient(create_app()) as c:
        c.app.state.redis = FakeRedis()
        for _ in range(2):
            r = c.delete("/v1/me")
            assert r.status_code == 204 and r.content == b""
            sc = r.headers["set-cookie"]
            assert "zeus_rid=" in sc and "Max-Age=0" in sc and "HttpOnly" in sc


def test_delete_with_forged_cookie_touches_nothing(monkeypatch):
    _env(monkeypatch)  # the DB URL is unreachable: any DB access would raise
    with TestClient(create_app()) as c:
        c.app.state.redis = FakeRedis()
        c.cookies.set(identity.COOKIE, f"{uuid.uuid4()}.deadbeef")
        assert c.delete("/v1/me").status_code == 204


def test_resident_hash_is_keyed_and_content_free():
    rid = str(uuid.uuid4())
    h = resident_hash(SECRET, rid)
    assert len(h) == 64 and rid not in h
    assert h != resident_hash("z" * 40, rid)


class _Req:
    def __init__(self, headers, host="10.0.0.5"):
        self.headers = headers
        self.client = type("C", (), {"host": host})()


def test_client_ip_trusts_forwarded_for_only_with_proxy_token(monkeypatch):
    monkeypatch.setenv("ZEUS_PROXY_TOKEN", "t" * 40)
    good = {"x-forwarded-for": "1.1.1.1, 2.2.2.2", "x-zeus-proxy-token": "t" * 40}
    assert client_ip(_Req(good)) == "2.2.2.2"  # last hop; earlier ones are spoofable
    assert client_ip(_Req({"x-forwarded-for": "1.1.1.1"})) == "10.0.0.5"
    monkeypatch.delenv("ZEUS_PROXY_TOKEN")
    assert client_ip(_Req(good)) == "10.0.0.5"


# ---------------------------------------------------------------- DB cascade test
def _admin_url() -> URL | None:
    raw = os.environ.get("ZEUS_TEST_ADMIN_URL")
    if raw:
        return make_url(raw).set(drivername="postgresql+psycopg")
    if os.environ.get("POSTGRES_USER"):
        return URL.create(
            "postgresql+psycopg",
            username=os.environ["POSTGRES_USER"],
            password=os.environ.get("POSTGRES_PASSWORD"),
            host=os.environ.get("POSTGRES_HOST", "localhost"),
            port=int(os.environ.get("POSTGRES_PORT", "5432")),
            database="postgres",
        )
    return None


@pytest.fixture(scope="module")
def app_db_url():
    admin = _admin_url()
    if admin is None:
        pytest.skip("no Postgres admin credentials (POSTGRES_USER / ZEUS_TEST_ADMIN_URL)")
    eng = create_engine(admin, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3})
    try:
        with eng.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)'))
            conn.execute(text(f'CREATE DATABASE "{TEST_DB}"'))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Postgres unavailable: {type(exc).__name__}")
    finally:
        eng.dispose()
    url = admin.set(database=TEST_DB)
    db = create_engine(url)
    with db.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS app"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto"))
    db.dispose()
    import zeus_api
    from alembic import command
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(Path(zeus_api.__file__).parent / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False))
    command.upgrade(cfg, "head")
    yield url
    eng = create_engine(admin, isolation_level="AUTOCOMMIT")
    with eng.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)'))
    eng.dispose()


def test_delete_me_cascades_and_writes_content_free_audit(monkeypatch, app_db_url):
    plain = app_db_url.set(drivername="postgresql").render_as_string(hide_password=False)
    _env(monkeypatch, plain)
    rid, other = str(uuid.uuid4()), str(uuid.uuid4())
    sync = create_engine(app_db_url)
    with sync.begin() as conn:
        for r in (rid, other):
            conn.execute(text("INSERT INTO app.residents (id) VALUES (:r)"), {"r": r})
            cid = conn.execute(
                text("INSERT INTO app.conversations (resident_id) VALUES (:r) RETURNING id"),
                {"r": r},
            ).scalar_one()
            mid = str(uuid.uuid4())
            conn.execute(
                text(
                    "INSERT INTO app.messages (id, conversation_id, role, text) "
                    "VALUES (:m, :c, 'assistant', 'secret answer')"
                ),
                {"m": mid, "c": cid},
            )
            conn.execute(
                text(
                    "INSERT INTO app.feedback (message_id, resident_id, rating) "
                    "VALUES (:m, :r, 'up')"
                ),
                {"m": mid, "r": r},
            )
            conn.execute(
                text(
                    "INSERT INTO app.wrong_answer_reports (message_id, resident_id, reason) "
                    "VALUES (:m, :r, 'wrong date')"
                ),
                {"m": mid, "r": r},
            )

    with TestClient(create_app()) as c:
        fake = FakeRedis()
        c.app.state.redis = fake
        c.cookies.set(identity.COOKIE, identity.encode(SECRET, rid))
        r = c.delete("/v1/me")
        assert r.status_code == 204 and "Max-Age=0" in r.headers["set-cookie"]
        assert f"zeus:rl:rid:{rid}" in fake.deleted
        c.cookies.set(identity.COOKIE, identity.encode(SECRET, rid))
        assert c.delete("/v1/me").status_code == 204  # idempotent

    with sync.connect() as conn:

        def count(sql, **p):
            return conn.execute(text(sql), p).scalar_one()

        for tbl in (
            "residents WHERE id",
            "conversations WHERE resident_id",
            "feedback WHERE resident_id",
            "wrong_answer_reports WHERE resident_id",
        ):
            assert count(f"SELECT count(*) FROM app.{tbl} = :r", r=rid) == 0  # noqa: S608
            assert count(f"SELECT count(*) FROM app.{tbl} = :r", r=other) == 1  # noqa: S608
        assert count("SELECT count(*) FROM app.messages") == 1
        rows = conn.execute(text("SELECT event, resident_hash FROM app.audit_log")).all()
        assert rows == [("resident_deleted", resident_hash(SECRET, rid))]  # once, not twice
    sync.dispose()
