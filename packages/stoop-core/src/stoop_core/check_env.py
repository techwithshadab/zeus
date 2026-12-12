"""`make check-env`: show which configuration each service will get, values masked."""

from __future__ import annotations

import os
import sys

from stoop_core.settings import (
    ClaudeSettings,
    ConfigError,
    LangfuseSettings,
    SocrataSettings,
    TavilySettings,
    load,
)

EXTERNAL = [
    "CLAUDE_AUTH_MODE",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "ANTHROPIC_API_KEY",
    "TAVILY_API_KEY",
    "SOCRATA_APP_TOKEN",
    "LANGFUSE_PUBLIC_KEY",
    "LANGFUSE_SECRET_KEY",
]


def _mask(value: str | None) -> str:
    if not value:
        return "∅ (not set)"
    if value.startswith("__GENERATE"):
        return "⚠ placeholder — run `make env`"
    if len(value) <= 8:
        return "set (****)"
    return f"set ({value[:4]}…{value[-2:]}, {len(value)} chars)"


def main() -> int:
    print("External keys")
    for name in EXTERNAL:
        print(f"  {name:<26} {_mask(os.environ.get(name))}")

    ok = True
    print("\nValidation")
    for cls in (ClaudeSettings, TavilySettings, SocrataSettings, LangfuseSettings):
        try:
            s = load(cls)
            if isinstance(s, TavilySettings):
                s.require()
            if isinstance(s, SocrataSettings):
                s.require()
            print(f"  ✓ {cls.__name__}")
        except ConfigError as exc:
            ok = False
            print(f"  ✗ {exc}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
