# Live conditions (radon, air quality, alerts…) are fetched by the pipeline on a schedule

**Status:** Accepted · **Date:** 2026-12-12

## Context

Neighborhood reports and answers should include live environmental and safety parameters: radon, air quality, weather alerts, flooding, extreme temperature, utility outages and typical insurance costs. Most of these have no Chicago Data Portal dataset. Tavily can find and extract them from official sources.

## Decision

A **Dagster asset** calls Tavily (Search + Extract, with a per-topic `include_domains` allowlist) at a cadence that fits each topic (radon monthly … weather alerts every 15 minutes). It normalises the results into `serving.live_conditions`, with sources, `retrieved_at` and `expires_at`. Agents and the UI read them through the deterministic `get_live_conditions` tool and endpoint. The agent's own Tavily tools remain for follow-up questions.

## Options considered

| | **A. Scheduled in pipeline (chosen)** | B. Live in the agent per turn | C. Live in the MCP server per call |
|---|---|---|---|
| Latency per turn | none (pre-fetched) | +2–8 s | +2–8 s |
| Cost | one fetch per area per cadence | one fetch per question | one fetch per call |
| Determinism and evals | reproducible snapshot | varies per run | varies per run |
| Shows in UI without a chat | yes (neighborhood report) | no | yes |
| Isolation | Tavily key stays in pipelines | already in the worker | would add a key and egress to the read-only MCP |

## Consequences

- Neighborhood reports load instantly and the same numbers appear in UI and chat. Eval runs can pin a snapshot.
- Data can be up to one cadence old. Every row shows `retrieved_at`, and expired rows are Degraded.
- **Amended after the first real run:** a `level` (low, moderate or high) comes **only** from a structured official API. Today that is the NWS alerts API (weather alerts, extreme temperature, flooding). Tavily topics (radon, air quality, outages, insurance) give cited summaries with level `unknown`. Parsing levels out of web text produced dangerous false readings: an unrelated 72% read as a radon rate, and warning *criteria* read as an active warning. That parser is removed and a regression test guards against it.
- Life-safety topics always link the official alert (NWS, OEMC) and never replace it.
- **Future:** where an official structured API exists (NWS alerts API, AirNow API), switch that topic from Tavily to the API for exact levels, keeping Tavily for discovery and topics without an API.
