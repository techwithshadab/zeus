import pytest
from sqlalchemy import text
from zeus_data import ErrorResult, ResolveLocationResult, resolve_location
from zeus_data.location import parse_address


@pytest.mark.parametrize(
    ("raw", "street", "zip_code"),
    [
        ("1234 North Example Avenue, Chicago, IL 60622", "1234 N EXAMPLE AVE", "60622"),
        ("1234 n. example ave apt 3", "1234 N EXAMPLE AVE", None),
        ("1234 N Example Ave Chicago IL", "1234 N EXAMPLE AVE", None),
        ("1200 W North Avenue", "1200 W NORTH AVE", None),
    ],
)
def test_parse_address_normalizes(raw, street, zip_code):
    parsed = parse_address(raw)
    assert parsed.street == street
    assert parsed.zip == zip_code
    assert parsed.outside_reason is None


@pytest.mark.parametrize(
    "raw",
    ["1234 Main St, Evanston, IL", "100 Main St 60201", "1 Elm St Oak Park", "5 Main St, Gary, IN"],
)
def test_parse_address_detects_outside_chicago(raw):
    assert parse_address(raw).outside_reason


def test_resolved_exact(serving_conn):
    r = resolve_location(serving_conn, "1234 North Example Avenue, Chicago, IL 60622")
    assert isinstance(r, ResolveLocationResult)
    assert r.status == "resolved"
    c = r.candidates[0]
    assert c.building_id == "1701100001"
    assert c.community_area.number == 24 and c.community_area.name == "WEST TOWN"
    assert c.ward == 1
    assert c.confidence == pytest.approx(0.98)
    assert {x.dataset_key for x in r.citations} >= {"cc_address_points", "chi_wards_2023"}
    assert r.degraded is False
    assert all(h.status == "fresh" for h in r.data_health)


def test_resolved_fuzzy_typo_same_house_number(serving_conn):
    r = resolve_location(serving_conn, "1234 N Exampel Ave")
    assert r.status == "resolved"
    assert r.candidates[0].address_id == "A-0001"
    assert r.candidates[0].confidence < 0.98


def test_fuzzy_wrong_house_number_is_not_auto_resolved(serving_conn):
    r = resolve_location(serving_conn, "1238 N Example Ave")
    assert r.status == "ambiguous"
    assert r.candidates


def test_ambiguous(serving_conn):
    r = resolve_location(serving_conn, "2200 Testing Blvd")
    assert r.status == "ambiguous"
    assert {c.building_id for c in r.candidates} == {"1336600003", "1626600004"}
    assert len(r.candidates) <= 5


def test_not_found(serving_conn):
    r = resolve_location(serving_conn, "9999 S Nowhere Lane")
    assert r.status == "not_found"
    assert r.candidates == []


def test_outside_chicago(serving_conn):
    r = resolve_location(serving_conn, "1234 Example Ave, Evanston, IL 60201")
    assert r.status == "outside_chicago"
    assert r.candidates == []


def test_coordinates(serving_conn):
    r = resolve_location(serving_conn, "41.92100, -87.64200")
    assert r.status == "resolved"
    assert r.candidates[0].building_id == "1432200002"
    out = resolve_location(serving_conn, "40.7128, -74.0060")
    assert out.status == "outside_chicago"


def test_degraded_when_a_required_dataset_is_stale(serving_conn):
    serving_conn.execute(
        text("update serving.dataset_health set status='stale' where dataset_key='chi_wards_2023'")
    )
    r = resolve_location(serving_conn, "1234 N Example Ave")
    assert r.degraded is True
    assert {h.dataset_key: h.status for h in r.data_health}["chi_wards_2023"] == "stale"


def test_missing_health_row_counts_as_degraded(serving_conn):
    serving_conn.execute(
        text("delete from serving.dataset_health where dataset_key='cc_address_points'")
    )
    r = resolve_location(serving_conn, "1234 N Example Ave")
    assert r.degraded is True


@pytest.mark.parametrize("q", ["", "   ", "x" * 500])
def test_invalid_input_is_an_error_value(serving_conn, q):
    r = resolve_location(serving_conn, q)
    assert isinstance(r, ErrorResult)
    assert r.error.code == "invalid_input"
