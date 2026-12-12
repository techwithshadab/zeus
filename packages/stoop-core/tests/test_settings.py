import pytest
from stoop_core.settings import (
    ClaudeAuthMode,
    ClaudeSettings,
    ConfigError,
    SecuritySettings,
    load,
)

STRONG = "x" * 40


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in (
        "STOOP_ENV",
        "CLAUDE_AUTH_MODE",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "ANTHROPIC_API_KEY",
        "APP_SECRET_KEY",
        "INTERNAL_SERVICE_TOKEN",
    ):
        monkeypatch.delenv(k, raising=False)


def test_session_mode_allowed_locally(monkeypatch):
    monkeypatch.setenv("STOOP_ENV", "local")
    monkeypatch.setenv("CLAUDE_AUTH_MODE", "session")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "tok")
    s = load(ClaudeSettings)
    assert s.claude_auth_mode is ClaudeAuthMode.SESSION
    env = s.subprocess_env()
    assert env == {"CLAUDE_CODE_OAUTH_TOKEN": "tok", "ANTHROPIC_API_KEY": ""}


@pytest.mark.parametrize("env", ["staging", "production"])
def test_session_mode_refused_outside_local(monkeypatch, env):
    monkeypatch.setenv("STOOP_ENV", env)
    monkeypatch.setenv("CLAUDE_AUTH_MODE", "session")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "tok")
    with pytest.raises(ConfigError, match="only allowed when STOOP_ENV=local"):
        load(ClaudeSettings)


def test_api_key_mode_requires_key(monkeypatch):
    monkeypatch.setenv("STOOP_ENV", "production")
    monkeypatch.setenv("CLAUDE_AUTH_MODE", "api_key")
    with pytest.raises(ConfigError, match="requires ANTHROPIC_API_KEY"):
        load(ClaudeSettings)


def test_api_key_mode_passes_only_api_key(monkeypatch):
    monkeypatch.setenv("STOOP_ENV", "production")
    monkeypatch.setenv("CLAUDE_AUTH_MODE", "api_key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "should-not-leak")
    env = load(ClaudeSettings).subprocess_env()
    assert env == {"ANTHROPIC_API_KEY": "sk-ant-test", "CLAUDE_CODE_OAUTH_TOKEN": ""}


def test_secrets_are_masked_in_repr(monkeypatch):
    monkeypatch.setenv("CLAUDE_AUTH_MODE", "api_key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-very-secret")
    assert "sk-ant-very-secret" not in repr(load(ClaudeSettings))


def test_placeholder_secrets_rejected(monkeypatch):
    monkeypatch.setenv("APP_SECRET_KEY", "__GENERATE__" + "x" * 30)
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", STRONG)
    with pytest.raises(ConfigError, match="placeholder"):
        load(SecuritySettings)


def test_short_secrets_rejected(monkeypatch):
    monkeypatch.setenv("APP_SECRET_KEY", "short")
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", STRONG)
    with pytest.raises(ConfigError, match="at least 32"):
        load(SecuritySettings)
