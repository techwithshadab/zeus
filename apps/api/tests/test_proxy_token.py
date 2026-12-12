from fastapi.testclient import TestClient
from zeus_api.main import create_app


def _env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:1/x")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:1/0")
    monkeypatch.setenv("APP_SECRET_KEY", "a" * 40)
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "b" * 40)


def test_v1_requires_proxy_token_when_configured(monkeypatch):
    _env(monkeypatch)
    monkeypatch.setenv("ZEUS_PROXY_TOKEN", "t" * 40)
    with TestClient(create_app()) as c:
        assert c.get("/healthz").status_code == 200  # health stays open
        assert c.get("/v1/meta").status_code == 403
        assert c.get("/v1/meta", headers={"X-Zeus-Proxy-Token": "wrong"}).status_code == 403
        assert c.get("/v1/meta", headers={"X-Zeus-Proxy-Token": "t" * 40}).status_code == 200


def test_no_token_configured_keeps_local_dev_open(monkeypatch):
    _env(monkeypatch)
    monkeypatch.delenv("ZEUS_PROXY_TOKEN", raising=False)
    with TestClient(create_app()) as c:
        assert c.get("/v1/meta").status_code == 200
