from fastapi.testclient import TestClient
from stoop_api.main import create_app


def test_healthz_and_meta(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:1/x")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:1/0")
    monkeypatch.setenv("APP_SECRET_KEY", "a" * 40)
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "b" * 40)
    with TestClient(create_app()) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        meta = client.get("/v1/meta").json()
        assert meta["official"] is False
        # dependencies are unreachable here -> readiness must report degraded, not crash
        r = client.get("/readyz")
        assert r.status_code == 503
        assert r.json()["status"] == "degraded"
