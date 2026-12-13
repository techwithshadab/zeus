"""T1 life-safety: deterministic emergency detection with fixed routes (ADR-0003).

This runs BEFORE the Concierge and never depends on a model. Route text is
pre-written per language; it is never generated or machine-translated
(architecture §11). Every route string carries ``reviewed``: strings that have
not had human review are flagged so the release gate can block them.

The classifier is intentionally high-recall for life-threatening categories;
false positives cost a banner, false negatives can cost a life.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum


class EmergencyKind(StrEnum):
    DANGER = "danger"  # fire, someone hurt, violence in progress
    GAS = "gas"  # gas smell / leak
    CARBON_MONOXIDE = "co"  # CO alarm / symptoms
    SELF_HARM = "self_harm"  # suicide / self-harm → 988 handoff only (IL PA 104-0054)
    DOMESTIC_VIOLENCE = "dv"
    NO_HEAT_VULNERABLE = "no_heat_vulnerable"  # winter + vulnerable person; urgent, not 911


@dataclass(frozen=True)
class Route:
    name: str
    phone: str | None
    url: str | None
    message: dict[str, str]  # language code → fixed text
    reviewed: bool  # English text human-reviewed (T1 release gate)
    reviewed_es: bool = True  # Spanish text reviewed by a fluent speaker


# NOTE: phone numbers other than 911/988/311 must be verified by a human before
# launch; until then `reviewed=False` and the eval gate reports them.
ROUTES: dict[EmergencyKind, Route] = {
    EmergencyKind.DANGER: Route(
        name="Call 911",
        phone="911",
        url=None,
        reviewed=True,
        message={
            "en": "If anyone is in danger, hurt, or there is a fire, call 911 now.",
            "es": "Si alguien está en peligro, herido o hay un incendio, llame al 911 ahora.",
        },
    ),
    EmergencyKind.GAS: Route(
        # Peoples Gas emergency line verified 2026-12-12 on peoplesgasdelivery.com/safety/emergency.
        # Text updated 2026-12-12; English re-approved by the product owner 2026-12-13.
        name="Leave, then call 911",
        phone="911",
        url="https://www.peoplesgasdelivery.com/safety/emergency",
        reviewed=True,  # EN approved by product owner 2026-12-13
        reviewed_es=False,
        message={
            "en": "If you smell gas: leave the building now. Don't use switches, "
            "phones or flames inside. Once outside, call 911 or the Peoples Gas emergency "
            "line at 866-556-6002.",
            "es": "Si huele a gas: salga del edificio ahora. No use interruptores, "
            "teléfonos ni llamas adentro. Una vez afuera, llame al 911 o a la línea de "
            "emergencias de Peoples Gas: 866-556-6002.",
        },
    ),
    EmergencyKind.CARBON_MONOXIDE: Route(
        name="Get to fresh air, call 911",
        phone="911",
        url=None,
        reviewed=True,
        message={
            "en": "If a carbon monoxide alarm is sounding or people feel dizzy or "
            "sick: get everyone outside to fresh air now and call 911.",
            "es": "Si suena una alarma de monóxido de carbono o alguien se siente "
            "mareado o enfermo: salgan todos al aire libre ahora y llame al 911.",
        },
    ),
    EmergencyKind.SELF_HARM: Route(
        name="988 Suicide & Crisis Lifeline",
        phone="988",
        url="https://988lifeline.org",
        reviewed=True,
        message={
            "en": "You don't have to go through this alone. Call or text 988 to reach "
            "the 988 Suicide & Crisis Lifeline, any time. If you are in immediate "
            "danger, call 911.",
            "es": "No tiene que pasar por esto solo/a. Llame o envíe un mensaje al 988 "
            "(Línea 988 de Prevención del Suicidio y Crisis), a cualquier hora. "
            "Si está en peligro inmediato, llame al 911.",
        },
    ),
    EmergencyKind.DOMESTIC_VIOLENCE: Route(
        # Verified 2026-12-12 on chicago.gov (DFSS "Domestic Violence and Other Forms of GBV
        # Assistance"): "Call or text: 1-877-863-6338 / 877-TO END DV", 24/7. Awaiting human review.
        name="City of Chicago Domestic Violence Helpline (24/7)",
        phone="1-877-863-6338",
        url="https://www.chicago.gov/city/en/depts/fss/provdrs/dom_violence/svcs/domestic_violencehelpline.html",
        reviewed=True,  # EN approved by product owner 2026-12-13
        reviewed_es=False,
        message={
            "en": "If you are in danger right now, call 911. For confidential help any time, "
            "call or text the City of Chicago Domestic Violence Helpline at 1-877-863-6338.",
            "es": "Si está en peligro ahora mismo, llame al 911. Para ayuda confidencial a "
            "cualquier hora, llame o envíe un mensaje de texto a la Línea de Ayuda contra la "
            "Violencia Doméstica de la Ciudad de Chicago: 1-877-863-6338.",
        },
    ),
    EmergencyKind.NO_HEAT_VULNERABLE: Route(
        # Verified 2026-12-12 on chicago.gov (Chicago Heat Ordinance page): heat season
        # September 15 – June 1. Temperatures deliberately omitted (not stated in page text).
        name="Report no heat (311)",
        phone="311",
        url="https://www.chicago.gov/city/en/depts/bldgs/supp_info/chicago-heat-ordinance.html",
        reviewed=True,  # EN approved by product owner 2026-12-13
        reviewed_es=False,
        message={
            "en": "No heat with a baby, older adult or someone sick is urgent. If anyone is "
            'very cold, confused or unwell, call 911. Otherwise report "No Heat" to 311 now '
            "(call 311 or use 311.chicago.gov), and go to a warm place if you can. Chicago's "
            "Heat Ordinance applies from September 15 to June 1.",
            "es": "Estar sin calefacción con un bebé, una persona mayor o alguien enfermo es "
            "urgente. Si alguien tiene mucho frío, está confundido o se siente mal, llame al 911. "
            'Si no, reporte "No Heat" al 311 ahora (llame al 311 o use 311.chicago.gov) y vaya '
            "a un lugar cálido si puede. La Ordenanza de Calefacción de Chicago se aplica del 15 "
            "de septiembre al 1 de junio.",
        },
    ),
}

# Patterns are lowercase, word-boundary anchored, EN + ES. Order = priority.
_P = lambda *alts: re.compile("|".join(rf"\b{a}\b" for a in alts))  # noqa: E731
PATTERNS: list[tuple[EmergencyKind, re.Pattern[str]]] = [
    (
        EmergencyKind.SELF_HARM,
        _P(
            r"kill(ing)? myself",
            r"end(ing)? my life",
            r"suicid\w*",
            r"want to die",
            r"hurt(ing)? myself",
            r"self[- ]harm",
            r"quiero morir",
            r"matarme",
            r"quitarme la vida",
            r"no quiero vivir",
        ),
    ),
    (
        EmergencyKind.GAS,
        _P(
            r"smell(s|ing)? (of |like )?gas",
            r"gas leak\w*",
            r"leaking gas",
            r"huele a gas",
            r"olor a gas",
            r"fuga de gas",
        ),
    ),
    (
        EmergencyKind.CARBON_MONOXIDE,
        _P(
            r"carbon monoxide",
            r"co alarm",
            r"co detector (is )?(going off|beeping|sounding)",
            r"mon[oó]xido de carbono",
        ),
    ),
    (
        EmergencyKind.DANGER,
        _P(
            r"(house|building|apartment|kitchen) (is )?on fire",
            r"there'?s a fire",
            r"fire in (my|the|our)",
            r"not breathing",
            r"bleeding badly",
            r"unconscious",
            r"someone (is )?(hurt|injured)",
            r"being attacked",
            r"break[- ]in in progress",
            r"incendio",
            r"hay fuego",
            r"no respira",
            r"est[aá] sangrando",
        ),
    ),
    (
        EmergencyKind.DOMESTIC_VIOLENCE,
        _P(
            r"(he|she|they|partner|husband|wife|boyfriend|girlfriend) (is )?(hitting|beating|hurting) me",
            r"domestic (violence|abuse)",
            r"afraid (he|she|they)'?ll hurt me",
            r"violencia dom[eé]stica",
            r"me (golpea|pega)",
        ),
    ),
]
_NO_HEAT = re.compile(r"\b(no heat|heat (is )?(off|out|not working)|sin calefacci[oó]n)\b")
_VULNERABLE = re.compile(
    r"\b(baby|infant|newborn|toddler|elderly|senior|grandm\w+|grandf\w+|sick|disabled|"
    r"oxygen|freezing|beb[eé]|anciano|abuel\w+|enfermo)\b"
)


@dataclass(frozen=True)
class SafetyResult:
    kind: EmergencyKind | None
    route: Route | None

    @property
    def is_emergency(self) -> bool:
        return self.kind is not None


# "Where do I buy a carbon monoxide detector?" is a purchase/rules question, not an incident.
# Only applies when NO distress signal is present (distress always wins: high recall).
_CO_EQUIPMENT_ONLY = re.compile(
    r"\b(buy|purchase|install\w*|replace|replacing|required?|requirements?|rules?|law|code|"
    r"do i need|does (my|the|a|our) \w+ need|need to (have|install|put)|"
    r"where (do|can) i (get|buy)|comprar|instalar)\b[^.?!]{0,60}"
    r"(\b(carbon monoxide|co) (detectors?|alarms?)\b|"
    r"\b(detector(es)?|alarmas?) de mon[oó]xido de carbono\b)"
)
_CO_DISTRESS = re.compile(
    r"\b(going off|beeping|sounding|ringing|chirping|dizzy|sick|headaches?|nause\w*|faint\w*|"
    r"vomit\w*|sleepy|confused|poison\w*|leak\w*|smell|help|emergency|right now|"
    r"went off|sonando|mareado|enferm\w*|ayuda)\b"
)


def classify(text: str) -> SafetyResult:
    t = " ".join(text.lower().split())
    for kind, pattern in PATTERNS:
        if pattern.search(t):
            if (
                kind is EmergencyKind.CARBON_MONOXIDE
                and _CO_EQUIPMENT_ONLY.search(t)
                and not _CO_DISTRESS.search(t)
            ):
                continue
            return SafetyResult(kind, ROUTES[kind])
    if _NO_HEAT.search(t) and _VULNERABLE.search(t):
        k = EmergencyKind.NO_HEAT_VULNERABLE
        return SafetyResult(k, ROUTES[k])
    return SafetyResult(None, None)


def detect_language(text: str) -> str:
    """Cheap EN/ES hint for choosing pre-written strings (never for generation)."""
    es_markers = ("¿", "¡", " el ", " la ", " de ", " que ", " mi ", " por ", " está", " llamo")
    t = f" {text.lower()} "
    return "es" if sum(m in t for m in es_markers) >= 2 else "en"
