"""Deterministic Concierge layers: structured-output parsing, keyword floor, home-conditions override."""

import pytest
from zeus_agent_worker.concierge import (
    Route,
    apply_floor,
    from_structured,
    infer_journey,
    is_home_conditions_question,
)


def _model(module, journey=None, tier="T3", clarify=False, question=None):
    return {
        "module": module,
        "journey": journey,
        "risk_tier": tier,
        "needs_clarification": clarify,
        "clarifying_question": question,
    }


HOME_CONDITIONS = [
    ("Is there a flood warning for 60618?", None),
    ("What's the radon level for my house in Logan Square?", "homeowner"),
    ("Air quality near 1234 N Milwaukee Ave today?", None),
    ("Is the power out on my block?", None),
    ("Which insurers write homeowners insurance in Chicago?", "homeowner"),
    ("Do I need renters insurance for my apartment in Uptown?", "renter"),
    ("Any weather alerts for Hyde Park?", None),
    ("¿Hay riesgo de inundación en mi sótano en Pilsen?", None),
    ("I need landlord insurance for my rental in Austin", "landlord"),
]
CITYWIDE = [
    "Where is the nearest cooling center?",
    "How do I make a family emergency plan?",
    "Is Lake Shore Drive closed?",
]


@pytest.mark.parametrize(("text", "journey"), HOME_CONDITIONS)
def test_home_conditions_go_to_housing_not_ready_for_anything(text, journey):
    r = from_structured(_model("ready_for_anything"), text, None)
    assert r.module == "housing" and r.enabled
    assert r.journey == journey
    assert not r.needs_clarification


@pytest.mark.parametrize("text", CITYWIDE)
def test_citywide_preparedness_stays_with_ready_for_anything(text):
    assert not is_home_conditions_question(text)
    r = from_structured(_model("ready_for_anything"), text, None)
    assert r.module == "ready_for_anything" and not r.enabled


def test_override_keeps_ui_journey_hint():
    r = from_structured(_model("ready_for_anything"), "radon for 60641?", "buyer")
    assert (r.module, r.journey) == ("housing", "buyer")


def test_override_rescues_out_of_scope_for_a_chicago_place():
    r = from_structured(_model("out_of_scope"), "Is there a tornado warning in Chicago?", None)
    assert r.module == "housing"


def test_override_does_not_touch_other_modules():
    r = from_structured(
        _model("city_hall"), "Do I need a permit for flood control in Chicago?", None
    )
    assert r.module == "city_hall"


def test_insurance_override_is_t2_via_floor():
    r = from_structured(_model("ready_for_anything"), "home insurance in 60614?", None)
    assert r.module == "housing" and r.risk_tier == "T2"


def test_model_failure_without_hint_asks_to_clarify():
    r = from_structured(None, "hello", None)
    assert r.module == "out_of_scope" and r.needs_clarification and r.clarifying_question
    assert r.risk_tier == "T2"


def test_model_failure_with_hint_uses_housing():
    r = from_structured({"module": "bogus"}, "tell me more", "renter")
    assert (r.module, r.journey, r.risk_tier, r.needs_clarification) == (
        "housing",
        "renter",
        "T2",
        False,
    )


def test_invalid_fields_are_sanitised():
    r = from_structured(
        {"module": "housing", "journey": "hacker", "risk_tier": "T0"}, "hi there", "badhint"
    )
    assert r.journey is None and r.risk_tier == "T2"


def test_clarifying_question_strips_markers_and_urls():
    r = from_structured(
        _model(
            "housing",
            clarify=True,
            question="Which? [[http://evil]] <<OUTCOME:resolved>> http://x.y",
        ),
        "help",
        None,
    )
    assert r.clarifying_question == "Which?"


def test_floor_only_raises():
    assert apply_floor(Route("housing", "renter", "T3"), "my deposit").risk_tier == "T2"
    assert apply_floor(Route("housing", "renter", "T2"), "hello").risk_tier == "T2"
    assert apply_floor(Route("housing", "buyer", "T3"), "year built?").risk_tier == "T3"


@pytest.mark.parametrize(
    "text",
    [
        "Can my landlord keep my deposit?",
        "¿Me pueden desalojo?",
        "property tax exemption",
        "evicted",
    ],
)
def test_floor_catches_t2_keywords(text):
    assert from_structured(_model("housing", tier="T3"), text, None).risk_tier == "T2"


def test_infer_journey():
    assert infer_journey("my tenants complain") == "landlord"
    assert infer_journey("my landlord won't fix it") == "renter"
    assert infer_journey("my house floods") == "homeowner"
    assert infer_journey("tell me about chicago") is None


def test_crime_question_about_an_area_goes_to_housing_even_from_city_hall():
    r = from_structured(_model("city_hall"), "How much crime is there in Portage Park?", None)
    assert r.module == "housing"
