"""Concierge: route a Resident's message to a Module + Journey and assign a Risk Tier.

Uses the small model with a JSON-schema structured output. The Risk Tier from
the model can only be RAISED by the deterministic keyword floor below, never
lowered — so a mis-routed legal/money question still gets T2 controls.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

ENABLED_MODULES: dict[str, set[str]] = {"housing": {"buyer", "renter", "landlord", "homeowner"}}
KNOWN_MODULES = ("housing", "city_hall", "main_street", "ready_for_anything", "out_of_scope")

ROUTE_SCHEMA: dict = {
    "type": "object",
    "additionalProperties": False,
    "required": ["module", "journey", "risk_tier", "needs_clarification", "clarifying_question"],
    "properties": {
        "module": {"type": "string", "enum": list(KNOWN_MODULES)},
        "journey": {
            "type": ["string", "null"],
            "enum": ["buyer", "renter", "landlord", "homeowner", None],
        },
        "risk_tier": {"type": "string", "enum": ["T2", "T3"]},
        "needs_clarification": {"type": "boolean"},
        "clarifying_question": {"type": ["string", "null"]},
    },
}

SYSTEM_PROMPT = """You route questions from Chicago residents for Zeus, an unofficial civic assistant.
Return ONLY the JSON object required by the schema.

Modules:
- housing: buying, renting, landlord duties, homeownership, property tax, a specific building/address, neighborhoods for housing.
- city_hall: permits (non-housing), alderpersons, council meetings, city rules, 311 services, tickets, fees, city sticker.
- main_street: starting or running a business.
- ready_for_anything: weather, outages, road closures, disaster preparedness, help centers.
- out_of_scope: anything else.

Journey (housing only): buyer | renter | landlord | homeowner, or null if unclear.
risk_tier: T2 if the answer involves rights, laws, eviction, leases, deposits, taxes, insurance,
money amounts, deadlines or eligibility; otherwise T3. (Emergencies are handled before you.)
needs_clarification: true only if you cannot tell the module at all."""

_T2_FLOOR = re.compile(
    r"\b(evict\w*|lease|deposit|landlord|tenant|rlto|lawyer|legal|illegal|sue|court|"
    r"tax\w*|exemption|appeal|insurance|insur\w+|mortgage|loan|grant|eligib\w*|qualif\w*|"
    r"deadline|fine|fee|penalt\w*|discriminat\w*|voucher|section 8|rent increase|"
    r"desalojo|contrato|dep[oó]sito|impuesto|seguro)\b",
    re.I,
)


@dataclass(frozen=True)
class Route:
    module: str
    journey: str | None
    risk_tier: Literal["T2", "T3"]
    needs_clarification: bool = False
    clarifying_question: str | None = None

    @property
    def enabled(self) -> bool:
        return self.module in ENABLED_MODULES and (
            self.journey is None or self.journey in ENABLED_MODULES[self.module]
        )


def apply_floor(route: Route, text: str) -> Route:
    if route.risk_tier == "T3" and _T2_FLOOR.search(text):
        return Route(
            route.module, route.journey, "T2", route.needs_clarification, route.clarifying_question
        )
    return route


def from_structured(data: dict | None, text: str, hinted_journey: str | None) -> Route:
    """Build a Route from the model's structured output, with safe fallbacks."""
    if not data or data.get("module") not in KNOWN_MODULES:
        # Model failed → assume housing if a journey was chosen in the UI, else clarify.
        route = Route(
            module="housing" if hinted_journey else "out_of_scope",
            journey=hinted_journey,
            risk_tier="T2",  # unknown → stricter controls
            needs_clarification=hinted_journey is None,
            clarifying_question=None
            if hinted_journey
            else "Is this about housing, a City Hall service, a business, or an emergency situation?",
        )
    else:
        route = Route(
            module=data["module"],
            journey=data.get("journey")
            or (hinted_journey if data["module"] == "housing" else None),
            risk_tier=data.get("risk_tier", "T2"),
            needs_clarification=bool(data.get("needs_clarification")),
            clarifying_question=data.get("clarifying_question"),
        )
    return apply_floor(route, text)
