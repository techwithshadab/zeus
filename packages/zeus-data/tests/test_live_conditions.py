from zeus_data import get_live_conditions
from zeus_data.models import ErrorResult, LiveConditionsResult


def test_most_specific_scope_wins_and_falls_back_to_citywide(serving_conn):
    r = get_live_conditions(serving_conn, community_area_number=1)
    assert isinstance(r, LiveConditionsResult)
    by_topic = {c.topic: c for c in r.conditions}
    assert by_topic["radon"].scope == "community_area"  # area row beats citywide
    assert by_topic["radon"].level == "moderate"
    assert by_topic["radon"].metric and by_topic["radon"].metric.value == 24.0
    assert by_topic["air_quality"].scope == "citywide"  # fallback
    assert r.live is True and r.degraded is True  # live web is never "verified"


def test_expired_rows_flagged_and_health_stale(serving_conn):
    r = get_live_conditions(serving_conn, community_area_number=1, topics=["air_quality"])
    assert r.conditions[0].expired is True
    assert r.data_health[0].status == "stale"


def test_unknown_level_never_invented(serving_conn):
    r = get_live_conditions(serving_conn, topics=["insurance_costs"])
    c = r.conditions[0]
    assert c.level == "unknown" and c.metric is None
    assert c.sources[0].trust_level == "web"


def test_citations_point_at_sources(serving_conn):
    r = get_live_conditions(serving_conn, community_area_number=1, topics=["radon"])
    assert [c.url for c in r.citations] == ["https://iema.illinois.gov/example-radon-cook"]


def test_invalid_inputs(serving_conn):
    assert isinstance(get_live_conditions(serving_conn, community_area_number=99), ErrorResult)
    assert isinstance(get_live_conditions(serving_conn, zip_code="90210"), ErrorResult)
    assert isinstance(get_live_conditions(serving_conn, topics=["vibes"]), ErrorResult)
