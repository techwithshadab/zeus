"""zeus_data.realtime against a fake Socrata (httpx.MockTransport) — no network, no database.

Covers every resolve_location status, the dossier (incl. the 311 < 3 suppression), the area
profile, crime facts, DATA_MODE dispatch and the TTL cache.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date

import httpx
import pytest
from sqlalchemy.exc import OperationalError
from zeus_core.settings import DataMode
from zeus_data import (
    ErrorResult,
    get_area_crime_facts,
    get_area_profile,
    get_building_dossier,
    resolve_location,
)
from zeus_data.modes import needs_connection, override_mode
from zeus_data.realtime import client
from zeus_data.realtime.building import years_before

PIN = "13214170270000"
PIN_B = "13214170280000"
BID = PIN[:10]

POINT = {
    "objectid": "1",
    "cmpaddabrv": "5142 W BELMONT AVE",
    "add_number": "5142",
    "post_code": "60641",
    "lat": "41.9389",
    "long": "-87.7559",
    "pin": PIN,
}
POINT_B = {**POINT, "objectid": "2", "pin": PIN_B, "lat": "41.9390"}

# dataset ids (registry) → short names used by the fake portal
DS = {
    "78yw-iddh": "points",
    "3723-97qp": "parcel_addresses",
    "nj4t-kc8j": "universe",
    "x54s-btds": "chars",
    "p293-wvbd": "wards",
    "igwz-8jzy": "areas",
    "vrxf-vc4k": "area_region",
    "22u3-xenr": "violations",
    "ydr8-5enu": "permits",
    "v6vf-nfxy": "311",
    "crg5-4zyp": "scofflaw",
    "kc9i-wq85": "vacant",
    "7bzs-jsyj": "house_share",
    "s6ha-ppgi": "affordable",
    "ijzp-q8t2": "crimes",
}
Handler = Callable[[dict[str, str]], "list[dict] | httpx.Response"]
_LITERAL = re.compile(r"'(?:[^']|'')*'")


def _default(name: str, p: dict[str, str]) -> list[dict] | httpx.Response:
    where, select = p.get("$where", ""), p.get("$select", "")
    if name == "points":
        if "cmpaddabrv='5142 W BELMONT AVE'" in where or "starts_with(pin" in where:
            return [POINT]
        if "within_circle" in where:
            return [POINT]
        return []
    if name == "parcel_addresses":
        return (
            [{"pin": PIN, "year": "2026", "prop_address_full": "5142 W BELMONT AVE"}]
            if ("pin10" in where)
            else []
        )
    if name == "universe":
        if "max(year)" in select:
            return [{"y": "2026"}]
        if "count(distinct" in select:
            return [{"n": "1000"}]
        return [{"pin": PIN, "year": "2026", "class": "211", "township_name": "Jefferson"}]
    if name == "wards":
        return [{"ward": "31"}]
    if name == "areas":
        return [{"area_numbe": "15", "community": "PORTAGE PARK"}]
    if name == "area_region":
        return [{"_feature_id": "15", "area_numbe": "15"}]
    if name == "violations":
        if "$group" in p:
            return [{"violation_status": "OPEN", "n": "1", "last": "2025-01-01T00:00:00.000"}]
        return [{"n": "1"}] if "count" in select else []
    if name == "311":
        if "sr_type, count" in select and "street_number" in where:
            return [
                {"sr_type": "No Heat", "n": "3"},
                {"sr_type": "Rodent Baiting/Rat Complaint", "n": "2"},
                {"sr_type": "Pothole in Street Complaint", "n": "1"},
            ]
        if "community_area, count" in select:
            return [{"community_area": "15", "n": "10"}]
        if "sr_type, count" in select:
            return [{"sr_type": "Street Light Out", "n": "50"}]
        return [{"n": "4"}]
    if name == "affordable":
        return [{"community_area_number": "15", "n": "1", "units": "20"}]
    if name == "crimes":
        return [
            {"year": "2023", "primary_type": "ROBBERY", "n": "6"},
            {"year": "2023", "primary_type": "BURGLARY", "n": "9"},
            {"year": str(client.now().year), "primary_type": "THEFT", "n": "2"},
            {"year": "1999", "primary_type": "THEFT", "n": "500"},  # outside the window
        ]
    if name in ("permits", "chars"):
        return [{"n": "0"}] if "count" in select else []
    return [{"n": "0"}]


@pytest.fixture
def portal(monkeypatch):
    """Fake portal; ``portal.override[name] = fn(params)`` customises one dataset."""

    class Portal:
        def __init__(self) -> None:
            self.calls: list[tuple[str, dict[str, str]]] = []
            self.override: dict[str, Handler] = {}

        def names(self) -> list[str]:
            return [n for n, _ in self.calls]

    fake = Portal()

    def handler(request: httpx.Request) -> httpx.Response:
        ds_id = request.url.path.rsplit("/", 1)[-1].removesuffix(".json")
        name = DS[ds_id]
        params = dict(request.url.params)
        fake.calls.append((name, params))
        # every string literal in a $where must be well-formed (no unescaped quote)
        assert "'" not in _LITERAL.sub("", params.get("$where", "")), params["$where"]
        out = fake.override[name](params) if name in fake.override else _default(name, params)
        return out if isinstance(out, httpx.Response) else httpx.Response(200, json=out)

    monkeypatch.delenv("SOCRATA_APP_TOKEN", raising=False)
    monkeypatch.setattr(client, "BACKOFF_SECONDS", 0)
    client.reset_settings()
    client.clear_cache()
    client.set_http_client(httpx.Client(transport=httpx.MockTransport(handler)))
    with override_mode(DataMode.LIVE):
        yield fake
    client.set_http_client(None)
    client.clear_cache()
    client.reset_settings()


def _fail(_params):
    return httpx.Response(500)


# --------------------------------------------------------------------------- resolve_location


def test_resolve_exact_resolved(portal):
    r = resolve_location(None, "5142 W Belmont Ave", timeout_seconds=5)
    assert r.status == "resolved" and r.degraded is False
    c = r.candidates[0]
    assert (c.building_id, c.ward, c.community_area.name) == (BID, 31, "PORTAGE PARK")
    assert r.citations


def test_same_address_on_two_parcels_resolves_with_parcel_note(portal):
    # One street address spread over several tax parcels (e.g. City Hall): not a real choice for
    # a Resident — City records match by address. Resolve, keep both candidates, explain.
    portal.override["points"] = lambda p: [POINT, POINT_B] if "cmpaddabrv=" in p["$where"] else []
    r = resolve_location(None, "5142 W Belmont Ave", timeout_seconds=5)
    assert r.status == "resolved" and len(r.candidates) == 2
    assert "2 tax parcels" in (r.message or "")


def test_resolve_not_found(portal):
    portal.override["points"] = lambda p: []
    r = resolve_location(None, "9999 W Nowhere Ave", timeout_seconds=5)
    assert r.status == "not_found" and r.candidates == [] and r.citations == []


def test_resolve_fuzzy_typo(portal):
    portal.override["points"] = lambda p: (
        [POINT] if "starts_with(st_name, 'BEL')" in p["$where"] else []
    )
    r = resolve_location(None, "5142 W Belmnt Ave", timeout_seconds=5)
    assert r.status == "resolved"
    assert r.candidates[0].normalized_address == "5142 W BELMONT AVE"
    assert r.candidates[0].confidence < 1


def test_resolve_coordinates(portal):
    r = resolve_location(None, "41.9389, -87.7559", timeout_seconds=5)
    assert r.status == "resolved" and r.candidates[0].building_id == BID


def test_resolve_outside_chicago_makes_no_calls(portal):
    assert resolve_location(None, "40.0, -87.6", timeout_seconds=5).status == "outside_chicago"
    assert resolve_location(None, "1 Main St, Evanston", timeout_seconds=5).status == (
        "outside_chicago"
    )
    assert portal.calls == []


@pytest.mark.parametrize("text", ["", "   ", "1" * 201])
def test_resolve_invalid_input(portal, text):
    r = resolve_location(None, text, timeout_seconds=5)
    assert isinstance(r, ErrorResult) and r.error.code == "invalid_input"
    assert portal.calls == []


def test_resolve_degraded_when_boundary_lookup_fails(portal):
    portal.override["wards"] = _fail
    r = resolve_location(None, "5142 W Belmont Ave", timeout_seconds=5)
    assert r.status == "resolved" and r.degraded is True
    assert r.candidates[0].ward is None
    health = {h.dataset_key: h.status for h in r.data_health}
    assert health["chi_wards_2023"] == "degraded"


def test_resolve_upstream_outage_is_error_value(portal):
    portal.override["points"] = _fail
    portal.override["parcel_addresses"] = _fail
    r = resolve_location(None, "5142 W Belmont Ave", timeout_seconds=5)
    assert isinstance(r, ErrorResult) and r.error.code == "upstream_error"


def test_user_text_is_quoted_in_soql(portal):
    resolve_location(None, "5142 W O'Brien St", timeout_seconds=5)  # quotes asserted in handler
    assert portal.calls
    assert client.lit("O'BRIEN") == "'O''BRIEN'"
    assert client.lit("x' OR '1'='1") == "'x'' OR ''1''=''1'"
    assert client.lit("a\x00b\nc") == "'abc'"


# --------------------------------------------------------------------------- dossier


def test_dossier_311_suppression_and_counts(portal):
    r = get_building_dossier(None, BID, timeout_seconds=5)
    b = r.building
    # anti-retaliation floor: types with fewer than 3 requests are never shown
    assert b.sr311_12m_by_type.counts == {"No Heat": 3}
    assert b.violations_open == 1 and b.ward == 31 and b.community_area_number == 15
    assert b.is_scofflaw is False and b.house_share_prohibited is False
    assert r.degraded is False and r.source_mode == "live"


def test_dossier_degraded_when_one_dataset_fails(portal):
    portal.override["permits"] = _fail
    r = get_building_dossier(None, BID, timeout_seconds=5)
    assert r.degraded is True
    assert r.building.permits_last_10y is None and r.building.recent_permits == []
    assert "chi_building_permits" not in r.building.source_freshness
    health = {h.dataset_key: h.status for h in r.data_health}
    assert health["chi_building_permits"] == "degraded" and health["chi_311"] == "fresh"


def test_dossier_not_found(portal):
    portal.override["points"] = lambda p: []
    portal.override["parcel_addresses"] = lambda p: []
    portal.override["universe"] = lambda p: []
    r = get_building_dossier(None, "0000000001", timeout_seconds=5)
    assert isinstance(r, ErrorResult) and r.error.code == "not_found"


@pytest.mark.parametrize(
    ("bid", "pin"), [("12", None), ("13214170x7", None), (BID, "99999999990000"), (BID, "123")]
)
def test_dossier_invalid_input_makes_no_calls(portal, bid, pin):
    r = get_building_dossier(None, bid, pin, timeout_seconds=5)
    assert isinstance(r, ErrorResult) and r.error.code == "invalid_input"
    assert portal.calls == []


def test_years_before_handles_leap_day():
    assert years_before(date(2028, 2, 29), 5) == date(2023, 2, 28)
    assert years_before(date(2026, 12, 12), 10) == date(2016, 12, 12)


# --------------------------------------------------------------------------- area


def test_area_profile(portal):
    r = get_area_profile(None, 15, timeout_seconds=5)
    p = r.profile
    assert p.community_area_name == "PORTAGE PARK"
    assert p.sr311_water_in_basement_12m == 4
    assert p.sr311_12m_top_types[0].sr_type == "Street Light Out"
    assert p.affordable_units == 20 and p.buildings_count == 1000
    assert p.reporting_caveat and r.degraded is False
    # citywide context is median/rate only — never a rank
    assert all("rank" not in m.metric for m in r.citywide_context)


def test_area_profile_degraded_when_311_fails(portal):
    portal.override["311"] = _fail
    r = get_area_profile(None, 15, timeout_seconds=5)
    assert r.degraded is True
    assert r.profile.sr311_12m_top_types == [] and r.profile.sr311_water_in_basement_12m is None
    assert r.profile.affordable_units == 20


@pytest.mark.parametrize("n", [0, 78, "x"])
def test_area_invalid_number(portal, n):
    assert get_area_profile(None, n, timeout_seconds=5).error.code == "invalid_input"
    assert get_area_crime_facts(None, n, timeout_seconds=5).error.code == "invalid_input"
    assert portal.calls == []


def test_crime_facts(portal):
    r = get_area_crime_facts(None, 15, timeout_seconds=5)
    year = client.now().year
    by = {(x.year, x.category): x for x in r.rows}
    assert len(r.rows) == 6 * 3  # 5 full years + YTD, three categories, zero-filled
    assert by[(2023, "violent")].incidents == 6 and by[(2023, "property")].incidents == 9
    assert by[(year, "property")].is_year_to_date is True
    assert not any(x.year < year - 5 for x in r.rows)
    assert r.caveat and r.cpd_data_url
    (name, params) = portal.calls[0]
    assert name == "crimes" and "community_area='15'" in params["$where"]


# --------------------------------------------------------------------------- mode dispatch


class _Result:
    def __init__(self, value):
        self.value = value

    def scalar(self):
        return self.value


class _Nested:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeConn:
    """Looks like a Connection whose warehouse has no serving tables."""

    def __init__(self, broken: bool = False) -> None:
        self.broken = broken

    def begin_nested(self):
        return _Nested()

    def execute(self, *args, **kwargs):
        if self.broken:
            raise OperationalError("select 1", {}, Exception("connection refused"))
        return _Result(None)  # to_regclass(...) is null → table missing


def test_auto_falls_back_to_live_when_serving_table_missing(portal):
    with override_mode(DataMode.AUTO):
        r = get_area_crime_facts(FakeConn(), 15, timeout_seconds=5)
    assert r.source_mode == "live" and portal.names() == ["crimes"]


def test_auto_without_connection_uses_live(portal):
    with override_mode(DataMode.AUTO):
        assert get_area_crime_facts(None, 15, timeout_seconds=5).source_mode == "live"


def test_auto_with_broken_warehouse_uses_live(portal):
    with override_mode(DataMode.AUTO):
        r = get_area_crime_facts(FakeConn(broken=True), 15, timeout_seconds=5)
    assert r.source_mode == "live"


def test_warehouse_mode_without_connection_errors_cleanly(portal):
    with override_mode(DataMode.WAREHOUSE):
        r = get_area_crime_facts(None, 15, timeout_seconds=5)
        r2 = resolve_location(None, "5142 W Belmont Ave", timeout_seconds=5)
    assert isinstance(r, ErrorResult) and r.error.code == "database_error"
    assert isinstance(r2, ErrorResult) and r2.error.code == "database_error"
    assert portal.calls == []  # never silently goes live


def test_warehouse_mode_with_broken_connection_errors_cleanly(portal):
    with override_mode(DataMode.WAREHOUSE):
        r = get_area_crime_facts(FakeConn(broken=True), 15, timeout_seconds=5)
    assert isinstance(r, ErrorResult) and r.error.code == "database_error"
    assert portal.calls == []


def test_needs_connection_follows_mode():
    with override_mode(DataMode.LIVE):
        assert needs_connection(get_area_profile) is False
    with override_mode(DataMode.AUTO):
        assert needs_connection(get_area_profile) is True


# --------------------------------------------------------------------------- cache


def test_cache_key_includes_args_and_mode(portal):
    get_area_crime_facts(None, 15, timeout_seconds=5)
    get_area_crime_facts(None, 15, timeout_seconds=9)  # timeout is not part of the key
    assert len(portal.calls) == 1
    get_area_crime_facts(None, 16, timeout_seconds=5)  # different args → new query
    assert len(portal.calls) == 2
    with override_mode(DataMode.AUTO):
        get_area_crime_facts(None, 15, timeout_seconds=5)  # different mode → own entry
    assert len(portal.calls) == 3


def test_errors_are_not_cached(portal):
    portal.override["crimes"] = _fail
    assert get_area_crime_facts(None, 15, timeout_seconds=5).error.code == "upstream_error"
    del portal.override["crimes"]
    assert get_area_crime_facts(None, 15, timeout_seconds=5).source_mode == "live"
