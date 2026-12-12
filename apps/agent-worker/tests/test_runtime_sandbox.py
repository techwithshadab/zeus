from pathlib import Path

from zeus_agent_worker.runtime import AgentSpec, ClaudeAgentSdkRuntime, McpEndpoint
from zeus_core.settings import ClaudeSettings, LimitsSettings, TavilySettings, load


def _runtime(monkeypatch) -> ClaudeAgentSdkRuntime:
    monkeypatch.setenv("ZEUS_ENV", "local")
    monkeypatch.setenv("CLAUDE_AUTH_MODE", "api_key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    return ClaudeAgentSdkRuntime(load(ClaudeSettings), load(LimitsSettings), load(TavilySettings))


def test_options_are_sandboxed(monkeypatch, tmp_path: Path):
    rt = _runtime(monkeypatch)
    spec = AgentSpec(
        role="module_agent",
        system_prompt="x",
        mcp=(McpEndpoint("chicago-data", "http://mcp:8100/mcp", allow=("mcp__chicago-data__*",)),),
    )
    opts = rt.build_options(spec, tmp_path)
    assert opts.tools == []  # no Bash/Read/Write/WebFetch
    assert opts.strict_mcp_config is True
    assert opts.setting_sources == []
    assert opts.allowed_tools == ["mcp__chicago-data__*"]
    assert set(opts.mcp_servers) == {"chicago-data"}
    assert opts.env["ANTHROPIC_API_KEY"] == "sk-ant-test"
    assert opts.env["CLAUDE_CODE_OAUTH_TOKEN"] == ""
    assert opts.env["CLAUDE_CONFIG_DIR"].startswith(str(tmp_path))
    assert opts.cwd == str(tmp_path)
    assert opts.max_budget_usd is not None and opts.max_turns is not None


def test_model_routing_is_configurable(monkeypatch):
    monkeypatch.setenv("CLAUDE_MODEL_CONCIERGE", "my-small-model")
    rt = _runtime(monkeypatch)
    assert rt.model_for("concierge") == "my-small-model"


def test_tavily_key_sent_as_header_not_in_env(monkeypatch, tmp_path: Path):
    rt = _runtime(monkeypatch)
    ep = rt.tavily_endpoint()
    assert ep is not None and ep.headers["Authorization"] == "Bearer tvly-test"
    opts = rt.build_options(AgentSpec("module_agent", "x", (ep,)), tmp_path)
    assert "TAVILY_API_KEY" not in opts.env
