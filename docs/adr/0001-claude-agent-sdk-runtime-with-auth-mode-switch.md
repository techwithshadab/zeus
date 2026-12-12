# Claude Agent SDK as the agent runtime, with an auth-mode switch

We run agents on the Claude Agent SDK (Python) behind our own `AgentRuntime` interface, instead of writing our own tool loop on the Messages API or using a framework like LangGraph. The main reason is that only the Agent SDK can authenticate with a developer's existing Claude Code login (`CLAUDE_CODE_OAUTH_TOKEN`), which we want for local development. It also gives us native MCP support (Tavily's MCP server), Agent Skills, subagents and hooks, which we use for tracing and guardrails. Auth is chosen by `CLAUDE_AUTH_MODE=session|api_key`. The app refuses to start in `session` mode when `ENV=production`, because Anthropic's terms do not allow serving other people on a Claude.ai subscription login.

## Consequences

- Each agent session runs a Claude Code subprocess. That is heavier per request than direct API calls, so the backend needs a bounded worker pool as concurrency grows.
- Modules depend only on `AgentRuntime`, so simple high-traffic Capabilities can later move to direct Messages API calls without rewriting them.
