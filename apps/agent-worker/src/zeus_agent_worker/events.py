"""Turn events — mirror docs/contracts.md §4 exactly (SSE event name + JSON data)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Literal

Outcome = Literal["resolved", "escalated", "emergency"]
RiskTier = Literal["T1", "T2", "T3"]
Stage = Literal["safety", "routing", "tools", "writing", "verifying"]
PanelType = Literal[
    "building_dossier",
    "area_profile",
    "area_crime_facts",
    "live_conditions",
    "insurance_providers",
    "checklist",
    "escalation",
    "next_step",
]
TrustLevel = Literal["official", "vetted", "news", "web"]


@dataclass(frozen=True)
class Event:
    event: str
    data: dict

    def to_json(self) -> str:
        return json.dumps({"event": self.event, "data": self.data}, default=str)

    @staticmethod
    def from_json(raw: str | bytes) -> Event:
        d = json.loads(raw)
        return Event(d["event"], d["data"])


def status(stage: Stage, label: str) -> Event:
    return Event("status", {"stage": stage, "label": label})


def emergency(name: str, phone: str | None, url: str | None, message: str) -> Event:
    return Event(
        "emergency", {"route": {"name": name, "phone": phone, "url": url}, "message": message}
    )


def token(text: str) -> Event:
    return Event("token", {"text": text})


def panel(type_: PanelType, data: dict) -> Event:
    return Event("panel", {"type": type_, "data": data})


@dataclass(frozen=True)
class Citation:
    id: str
    title: str
    url: str
    trust_level: TrustLevel
    as_of: str | None = None


def citation(c: Citation) -> Event:
    return Event("citation", asdict(c))


def done(
    outcome: Outcome,
    risk_tier: RiskTier,
    message_id: str,
    trace_id: str | None,
    module: str | None = None,
    journey: str | None = None,
) -> Event:
    data: dict = {
        "outcome": outcome,
        "risk_tier": risk_tier,
        "message_id": message_id,
        "trace_id": trace_id,
    }
    # Additive (contracts §4): which Module/Journey answered, when routing happened.
    if module is not None:
        data["module"] = module
        data["journey"] = journey
    return Event("done", data)


def error(code: str, message: str) -> Event:
    return Event("error", {"code": code, "message": message})


@dataclass
class TurnRecord:
    """What the API persists once a turn finishes."""

    text: str = ""
    outcome: Outcome = "resolved"
    risk_tier: RiskTier = "T3"
    module: str | None = None
    journey: str | None = None
    citations: list[Citation] = field(default_factory=list)
    trace_id: str | None = None
    cost_usd: float | None = None
