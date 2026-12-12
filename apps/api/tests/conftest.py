import pytest
from zeus_data.testing import serving_conn, serving_engine  # noqa: F401 — pytest fixtures


@pytest.fixture(autouse=True)
def _no_proxy_token_from_env(monkeypatch):
    """A developer's exported .env may set ZEUS_PROXY_TOKEN; tests that need it set it explicitly."""
    monkeypatch.delenv("ZEUS_PROXY_TOKEN", raising=False)
