"""GET /v1/insurance/averages: Community Area names from the warehouse or live (no network)."""

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from zeus_api.main import create_app
from zeus_api.routes import data as data_routes
from zeus_data.realtime import client as live_client

_AVG_DDL = """
create table serving.insurance_averages (
    scope text, scope_key text, line text, basis text, source_key text, annual_usd float8,
    data_year int, source_title text, source_url text, trust_level text,
    retrieved_at timestamptz, expires_at timestamptz
)
"""


def _app(monkeypatch, conn):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:1/x")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:1/0")
    monkeypatch.setenv("APP_SECRET_KEY", "a" * 40)
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "b" * 40)
    app = create_app()
    app.dependency_overrides[data_routes.get_data_connection] = lambda: conn
    return app


@pytest.fixture
def portal(monkeypatch):
    """Fake Socrata: the Community Areas boundary dataset (names only)."""
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert "igwz-8jzy" in request.url.path
        assert "the_geom" not in request.url.params.get("$select", "")
        return httpx.Response(
            200,
            json=[
                {"area_numbe": "24", "community": "WEST TOWN"},
                {"area_numbe": "7", "community": "LINCOLN PARK"},
                {"area_numbe": "99", "community": "NOT AN AREA"},
            ],
        )

    live_client.reset_settings()
    live_client.clear_cache()
    live_client.set_http_client(httpx.Client(transport=httpx.MockTransport(handler)))
    yield calls
    live_client.set_http_client(None)
    live_client.clear_cache()


@pytest.fixture
def with_averages(serving_conn):
    serving_conn.execute(text(_AVG_DDL))
    serving_conn.execute(
        text(
            "insert into serving.insurance_averages values ('state', 'IL', 'homeowners', "
            "'official', 'naic', 1500, 2022, 'NAIC report', 'https://content.naic.org/x.pdf', "
            "'official', now(), now() + interval '30 days')"
        )
    )
    return serving_conn


def test_names_fall_back_to_live_socrata_with_cache(monkeypatch, with_averages, portal):
    with TestClient(_app(monkeypatch, with_averages)) as c:
        body = c.get("/v1/insurance/averages").json()
        assert [a["community_area_name"] for a in body["averages"]] == [
            "Lincoln Park",
            "West Town",
        ]
        assert body["averages"][0]["homeowners_annual_usd"] == 1500
        assert body["community_area_names_source"] == "live"
        assert any(ct["dataset_key"] == "chi_community_areas" for ct in body["citations"])
        assert len(portal) == 1
        c.get("/v1/insurance/averages")
        assert len(portal) == 1  # served from the TTL cache


def test_names_from_clean_table_when_present(monkeypatch, with_averages, portal):
    with_averages.execute(text("create schema if not exists clean"))
    with_averages.execute(
        text(
            "create table clean.community_areas (community_area_number int, "
            "community_area_name text)"
        )
    )
    with_averages.execute(text("insert into clean.community_areas values (24, 'WEST TOWN')"))
    with TestClient(_app(monkeypatch, with_averages)) as c:
        body = c.get("/v1/insurance/averages").json()
    assert [a["community_area_number"] for a in body["averages"]] == [24]
    assert body["community_area_names_source"] == "warehouse"
    assert portal == []


def test_live_portal_down_degrades_cleanly(monkeypatch, with_averages):
    live_client.clear_cache()
    monkeypatch.setattr(live_client, "BACKOFF_SECONDS", 0)
    live_client.set_http_client(
        httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    )
    try:
        with TestClient(_app(monkeypatch, with_averages)) as c:
            r = c.get("/v1/insurance/averages")
    finally:
        live_client.set_http_client(None)
    assert r.status_code == 200
    body = r.json()
    assert body["averages"] == [] and body["degraded"] is True
    assert body["official"]["homeowners_annual_usd"] == 1500


def test_no_warehouse_connection_is_not_a_500(monkeypatch, portal):
    with TestClient(_app(monkeypatch, None)) as c:
        r = c.get("/v1/insurance/averages")
    assert r.status_code == 200
    body = r.json()
    assert body["averages"] == [] and "being refreshed" in body["note"]
    assert portal == []  # no averages → no need for names
