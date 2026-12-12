"""AgentRuntime: the only seam Modules depend on (ADR-0001).

`ClaudeAgentSdkRuntime` builds sandboxed Claude Agent SDK options:

* **No built-in tools.** ``tools=[]`` disables Bash/Read/Write/WebFetch/…;
  agents can only call the MCP tools we allow-list (architecture §15.1).
* **Only declared MCP servers** (``strict_mcp_config``) — the user's or
  host's Claude Code config can never add servers.
* **No ambient settings** — ``setting_sources=[]`` so nothing from
  ``~/.claude`` (memory, hooks, plugins) leaks into a Resident's session.
* **Fresh empty cwd per session.**
* **Minimal subprocess env** — exactly one Claude credential, matching
  ``CLAUDE_AUTH_MODE``; no database credentials exist in this container.
"""

from __future__ import annotations

import tempfile
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from claude_agent_sdk import ClaudeAgentOptions
from zeus_core.settings import ClaudeSettings, LimitsSettings, TavilySettings


@dataclass(frozen=True)
class McpEndpoint:
    name: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    # Glob of tools the agent may call on this server, e.g. "mcp__chicago-data__*"
    allow: tuple[str, ...] = ()


@dataclass(frozen=True)
class AgentSpec:
    """What a Module/Journey asks the runtime to run."""

    role: str  # "concierge" | "module_agent" | "subagent" | "verifier" | "judge"
    system_prompt: str
    mcp: tuple[McpEndpoint, ...] = ()
    output_schema: dict | None = None  # JSON schema → ResultMessage.structured_output
    stream_partial: bool = False  # emit token-level StreamEvents


class AgentRuntime(Protocol):
    def stream(self, spec: AgentSpec, prompt: str) -> AsyncIterator[object]: ...


class ClaudeAgentSdkRuntime:
    def __init__(
        self,
        claude: ClaudeSettings,
        limits: LimitsSettings,
        tavily: TavilySettings | None = None,
    ) -> None:
        self._claude = claude
        self._limits = limits
        self._tavily = tavily

    # -- model routing -------------------------------------------------------
    def model_for(self, role: str) -> str:
        return {
            "concierge": self._claude.claude_model_concierge,
            "module_agent": self._claude.claude_model_module_agent,
            "subagent": self._claude.claude_model_subagent,
            "verifier": self._claude.claude_model_verifier,
            "judge": self._claude.claude_model_judge,  # evals only (evals/run.py --judge)
        }.get(role, self._claude.claude_model_module_agent)

    # -- MCP wiring ----------------------------------------------------------
    def tavily_endpoint(self) -> McpEndpoint | None:
        if self._tavily is None or self._tavily.tavily_api_key is None:
            return None
        return McpEndpoint(
            name="tavily",
            url=self._tavily.tavily_mcp_url,
            headers={"Authorization": f"Bearer {self._tavily.tavily_api_key.get_secret_value()}"},
            allow=("mcp__tavily__*",),
        )

    def chicago_data_endpoint(self, url: str, token: str) -> McpEndpoint:
        return McpEndpoint(
            name="chicago-data",
            url=url,
            headers={"Authorization": f"Bearer {token}"},
            allow=("mcp__chicago-data__*",),
        )

    def build_options(self, spec: AgentSpec, workdir: Path) -> ClaudeAgentOptions:
        servers = {
            ep.name: {"type": "http", "url": ep.url, "headers": dict(ep.headers)} for ep in spec.mcp
        }
        allowed = [pattern for ep in spec.mcp for pattern in ep.allow]
        # Per-session Claude Code state dir inside the throwaway cwd: sessions
        # never share history/config, and nothing persists after the turn.
        config_dir = workdir / ".claude"
        config_dir.mkdir(mode=0o700, exist_ok=True)
        env = {**self._claude.subprocess_env(), "CLAUDE_CONFIG_DIR": str(config_dir)}
        return ClaudeAgentOptions(
            system_prompt=spec.system_prompt,
            model=self.model_for(spec.role),
            tools=[],  # disable ALL Claude Code built-in tools
            allowed_tools=allowed,
            mcp_servers=servers,
            strict_mcp_config=True,
            setting_sources=[],
            permission_mode="dontAsk",
            max_turns=self._limits.agent_max_turns,
            max_budget_usd=self._limits.per_turn_budget_usd,
            cwd=str(workdir),
            env=env,
            output_format=(
                {"type": "json_schema", "schema": spec.output_schema}
                if spec.output_schema
                else None
            ),
            include_partial_messages=spec.stream_partial,
        )

    async def stream(self, spec: AgentSpec, prompt: str) -> AsyncIterator[object]:
        from claude_agent_sdk import query

        # ignore_cleanup_errors: the CLI may still be flushing state files when we exit.
        with tempfile.TemporaryDirectory(prefix="zeus-session-", ignore_cleanup_errors=True) as tmp:
            options = self.build_options(spec, Path(tmp))
            async for message in query(prompt=prompt, options=options):
                yield message
