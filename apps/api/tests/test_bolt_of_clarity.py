from zeus_api.routes.data import bolt_of_clarity

RADON = {
    "topic": "radon",
    "level": "unknown",
    "summary": "In ZIP 60641, 16.2% of 377 tests…",
    "sources": [],
}
ALERT = {
    "topic": "extreme_temperature",
    "level": "high",
    "summary": "Extreme Cold Warning until 9 AM",
    "sources": [{"url": "https://api.weather.gov/alerts/x"}],
}


def test_active_high_alert_comes_first_for_everyone():
    for mode in ("buy", "rent"):
        step = bolt_of_clarity(mode, {"conditions": [RADON, ALERT]})
        assert step["title"] == "Check the active weather alert first"
        assert step["action"]["url"] == "https://api.weather.gov/alerts/x"


def test_buyers_get_radon_testing_with_exact_local_figure():
    step = bolt_of_clarity("buy", {"conditions": [RADON]})
    assert "radon" in step["title"].lower() and "16.2%" in step["detail"]


def test_renters_get_building_check_and_errors_are_tolerated():
    step = bolt_of_clarity("rent", {"error": {"code": "not_found", "message": "x"}})
    assert step["title"] == "Look up the building before you sign"
