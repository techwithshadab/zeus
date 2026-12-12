"""Typed, validated configuration for every Zeus service.

Design rules
------------
* Every value comes from the environment (or a mounted secret file in
  ``/run/secrets/<lower_case_name>``); nothing is hard-coded.
* Each service composes only the settings groups it needs, so a container is
  never handed credentials it does not use (architecture §15.1 — e.g. the
  agent-worker gets no database credentials).
* Secrets are ``SecretStr`` so they never appear in logs or reprs.
* Validation fails fast at startup with an actionable message.
"""

from __future__ import annotations

import os
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SECRETS_DIR = "/run/secrets"


def _base_config() -> SettingsConfigDict:
    return SettingsConfigDict(
        env_file=os.environ.get("ZEUS_ENV_FILE"),  # optional; compose passes env directly
        extra="ignore",
        case_sensitive=False,
        secrets_dir=_SECRETS_DIR if Path(_SECRETS_DIR).is_dir() else None,
    )


class Environment(StrEnum):
    LOCAL = "local"
    STAGING = "staging"
    PRODUCTION = "production"


class ClaudeAuthMode(StrEnum):
    SESSION = "session"
    API_KEY = "api_key"


class ConfigError(RuntimeError):
    """Raised when configuration is invalid; message is safe to print."""


# --------------------------------------------------------------------------- groups


class RuntimeSettings(BaseSettings):
    model_config = _base_config()

    zeus_env: Environment = Environment.LOCAL
    log_level: str = "INFO"

    @property
    def is_production(self) -> bool:
        return self.zeus_env is Environment.PRODUCTION


class ClaudeSettings(BaseSettings):
    """Claude auth + model routing (ADR-0001)."""

    model_config = _base_config()

    zeus_env: Environment = Environment.LOCAL
    claude_auth_mode: ClaudeAuthMode = ClaudeAuthMode.API_KEY
    claude_code_oauth_token: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None

    claude_model_concierge: str = "claude-haiku-5-5"
    claude_model_module_agent: str = "claude-sonnet-5-5"
    claude_model_subagent: str = "claude-sonnet-5-5"
    claude_model_verifier: str = "claude-sonnet-5-5"
    claude_model_judge: str = "claude-opus-5-5"

    @model_validator(mode="after")
    def _check_auth(self) -> Self:
        if self.claude_auth_mode is ClaudeAuthMode.SESSION:
            if self.zeus_env is not Environment.LOCAL:
                raise ValueError(
                    "CLAUDE_AUTH_MODE=session is only allowed when ZEUS_ENV=local. "
                    "Use CLAUDE_AUTH_MODE=api_key with ANTHROPIC_API_KEY for "
                    f"ZEUS_ENV={self.zeus_env.value} (ADR-0001)."
                )
            if not _present(self.claude_code_oauth_token):
                raise ValueError(
                    "CLAUDE_AUTH_MODE=session requires CLAUDE_CODE_OAUTH_TOKEN "
                    "(create one with `claude setup-token`)."
                )
        elif not _present(self.anthropic_api_key):
            raise ValueError("CLAUDE_AUTH_MODE=api_key requires ANTHROPIC_API_KEY.")
        return self

    def subprocess_env(self) -> dict[str, str]:
        """The *only* credentials handed to the Claude Code subprocess.

        Exactly one credential is passed, matching the auth mode, and the other
        is explicitly blanked so an inherited value can never leak in.
        """
        if self.claude_auth_mode is ClaudeAuthMode.SESSION:
            assert self.claude_code_oauth_token is not None
            return {
                "CLAUDE_CODE_OAUTH_TOKEN": self.claude_code_oauth_token.get_secret_value(),
                "ANTHROPIC_API_KEY": "",
            }
        assert self.anthropic_api_key is not None
        return {
            "ANTHROPIC_API_KEY": self.anthropic_api_key.get_secret_value(),
            "CLAUDE_CODE_OAUTH_TOKEN": "",
        }


class TavilySettings(BaseSettings):
    model_config = _base_config()

    tavily_api_key: SecretStr | None = None
    tavily_mcp_url: str = "https://mcp.tavily.com/mcp/"

    def require(self) -> Self:
        if not _present(self.tavily_api_key):
            raise ConfigError("TAVILY_API_KEY is required for this service.")
        return self


class SocrataSettings(BaseSettings):
    model_config = _base_config()

    socrata_app_token: SecretStr | None = None
    chicago_socrata_domain: str = "data.cityofchicago.org"
    cook_county_socrata_domain: str = "datacatalog.cookcountyil.gov"

    def require(self) -> Self:
        if not _present(self.socrata_app_token):
            raise ConfigError(
                "SOCRATA_APP_TOKEN is required (unauthenticated Socrata calls are throttled)."
            )
        return self


class DataMode(StrEnum):
    """Where the data tools read from (ADR-0008)."""

    AUTO = "auto"  # warehouse when its tables exist and are fresh, else live Socrata
    WAREHOUSE = "warehouse"  # serving.* tables only (pre-built by the pipeline)
    LIVE = "live"  # Socrata portals directly, in real time


class DataModeSettings(BaseSettings):
    """``DATA_MODE`` switch for the zeus-data tools (api + mcp-chicago-data)."""

    model_config = _base_config()

    data_mode: DataMode = DataMode.LIVE
    data_live_cache_seconds: int = Field(600, ge=0)


class DatabaseSettings(BaseSettings):
    """A single Postgres connection for one *role*.

    Each service gets its own ``DATABASE_URL`` built by compose from the
    role-specific password, so roles stay least-privilege.
    """

    model_config = _base_config()

    database_url: SecretStr

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url.get_secret_value()
        return url.replace("postgresql://", "postgresql+psycopg://", 1)


class RedisSettings(BaseSettings):
    model_config = _base_config()

    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")


class LangfuseSettings(BaseSettings):
    model_config = _base_config()

    langfuse_enabled: bool = True
    langfuse_host: str = "http://langfuse-web:3000"
    langfuse_public_key: SecretStr | None = None
    langfuse_secret_key: SecretStr | None = None

    @property
    def active(self) -> bool:
        return (
            self.langfuse_enabled
            and _present(self.langfuse_public_key)
            and _present(self.langfuse_secret_key)
        )


class SecuritySettings(BaseSettings):
    model_config = _base_config()

    zeus_env: Environment = Environment.LOCAL
    app_secret_key: SecretStr
    internal_service_token: SecretStr

    @model_validator(mode="after")
    def _strong_enough(self) -> Self:
        for name in ("app_secret_key", "internal_service_token"):
            value = getattr(self, name).get_secret_value()
            if len(value) < 32:
                raise ValueError(f"{name.upper()} must be at least 32 characters.")
            if value.startswith("__GENERATE"):
                raise ValueError(f"{name.upper()} still has its placeholder; run `make env`.")
        return self


class LimitsSettings(BaseSettings):
    """Cost / abuse / latency guards (architecture §15.2)."""

    model_config = _base_config()

    daily_spend_cap_usd: float = Field(25.0, gt=0)
    per_turn_budget_usd: float = Field(0.50, gt=0)
    agent_max_turns: int = Field(12, ge=1, le=50)
    agent_worker_pool_size: int = Field(4, ge=1, le=64)
    agent_turn_timeout_seconds: int = Field(120, ge=5)
    tool_timeout_seconds: int = Field(15, ge=1)


class EmailSettings(BaseSettings):
    model_config = _base_config()

    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    email_from: str = "Zeus <no-reply@zeus.local>"


# --------------------------------------------------------------------------- helpers


def _present(value: SecretStr | None) -> bool:
    if value is None:
        return False
    raw = value.get_secret_value().strip()
    return bool(raw) and not raw.startswith("__GENERATE")


def load[T: BaseSettings](cls: type[T]) -> T:
    """Instantiate a settings group, converting validation errors to ConfigError."""
    from pydantic import ValidationError

    try:
        return cls()  # type: ignore[call-arg]
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or cls.__name__}: {e['msg']}"
            for e in exc.errors()
        )
        raise ConfigError(f"Invalid configuration ({cls.__name__}): {problems}") from None


@lru_cache
def runtime() -> RuntimeSettings:
    return load(RuntimeSettings)
