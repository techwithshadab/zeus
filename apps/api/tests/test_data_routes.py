import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from zeus_api.main import create_app
from zeus_api.routes import data as data_routes


@pytest.fixture
def client(monkeypatch, serving_conn):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:1/x")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:1/0")
    monkeypatch.setenv("APP_SECRET_KEY", "a" * 40)
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "b" * 40)
    app = create_app()
    app.dependency_overrides[data_routes.get_data_connection] = lambda: serving_conn
    with TestClient(app) as c:
        yield c


def test_resolve(client):
    r = client.get("/v1/locations/resolve", params={"q": "1234 N Example Ave"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "resolved"
    assert body["candidates"][0]["community_area"] == {"number": 24, "name": "WEST TOWN"}
    assert body["citations"] and body["data_health"] and body["degraded"] is False


def test_resolve_ambiguous_and_outside(client):
    assert (
        client.get("/v1/locations/resolve", params={"q": "2200 Testing Blvd"}).json()["status"]
        == "ambiguous"
    )
    assert (
        client.get("/v1/locations/resolve", params={"q": "1 Main St, Evanston, IL"}).json()[
            "status"
        ]
        == "outside_chicago"
    )
    assert client.get("/v1/locations/resolve", params={"q": ""}).status_code == 422


def test_dossier(client):
    r = client.get("/v1/buildings/1701100001/dossier", params={"pin14": "17011000010000"})
    assert r.status_code == 200
    body = r.json()
    assert body["building"]["taxpayer_of_record"]["label"] == "Taxpayer of record"
    assert body["parcel"]["pin14"] == "17011000010000"


def test_dossier_errors_use_contract_shape(client):
    r = client.get("/v1/buildings/9999999999/dossier")
    assert r.status_code == 404
    assert r.json() == {
        "error": {"code": "not_found", "message": "No building found with building_id 9999999999."}
    }
    bad = client.get("/v1/buildings/12/dossier")
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "invalid_input"


def test_area_profile_and_degraded(client, serving_conn):
    assert client.get("/v1/areas/24/profile").json()["degraded"] is False
    serving_conn.execute(
        text("update serving.dataset_health set status='stale' where dataset_key='chi_311'")
    )
    body = client.get("/v1/areas/24/profile").json()
    assert body["degraded"] is True
    assert client.get("/v1/areas/99/profile").status_code == 422
    assert client.get("/v1/areas/1/profile").status_code == 404


def test_datasets_health(client):
    body = client.get("/v1/datasets/health").json()
    assert len(body["datasets"]) == 14
    assert body["citations"] == []


def test_openapi_exposes_result_schemas(client):
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    for name in (
        "ResolveLocationResult",
        "BuildingDossierResult",
        "AreaProfileResult",
        "DatasetHealthResult",
        "ErrorResult",
    ):
        assert name in schemas


def test_insurance_providers(client):
    body = client.get("/v1/insurance/providers").json()
    assert body["line"] == "homeowners" and body["live"] is True and body["degraded"] is True
    assert [p["rank_by_market_share"] for p in body["providers"]] == [1, 2]
    assert body["ordering_rule"].endswith("not a recommendation")
    renters = client.get("/v1/insurance/providers?line=renters")
    assert renters.status_code == 404 and renters.json()["error"]["code"] == "not_found"
    assert client.get("/v1/insurance/providers?line=auto").status_code == 422
