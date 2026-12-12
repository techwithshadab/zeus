import pytest
from zeus_data.testing import serving_conn, serving_engine  # noqa: F401 — pytest fixtures


@pytest.fixture(autouse=True)
def _no_proxy_token_from_host_env(monkeypatch):
    """A developer's exported .env may set ZEUS_PROXY_TOKEN; tests opt in explicitly."""
    monkeypatch.delenv("ZEUS_PROXY_TOKEN", raising=False)
