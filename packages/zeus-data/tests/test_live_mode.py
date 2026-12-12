"""DATA_MODE=live implementations (httpx MockTransport) and auto-mode selection."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import text
from zeus_core.settings import DataMode
from zeus_data import (
    get_area_crime_facts,
    get_area_profile,
    get_building_dossier,
    resolve_location,
)
from zeus_data.crime_categories import crime_category
from zeus_data.modes import override_mode
from zeus_data.realtime import client

PIN = "13214170270000"
BID = PIN[:10]


def _route(request: httpx.Request) -> httpx.Response:  # noqa: C901, PLR0911
    path = request.url.path
    where = request.url.params.get("$where", "")
    select = request.url.params.get("$select", "")
    rows: list[dict] = []
    if "78yw-iddh" in path:  # address points
        if "cmpaddabrv='5142 W BELMONT AVE'" in where or "starts_with(pin" in where:
            rows = [
                {
                    "objectid": "1",
                    "cmpaddabrv": "5142 W BELMONT AVE",
                    "add_number": "5142",
                    "post_code": "60641",
                    "lat": "41.9389",
                    "long": "-87.7559",
                    "pin": PIN,
                }
            ]
    elif "3723-97qp" in path:  # parcel addresses
        if "pin10" in where:
            rows = [
                {
                    "pin": PIN,
                    "year": "2026",
                    "prop_address_full": "5142 W BELMONT AVE",
                    "mail_address_name": "JANE Q DOEWRIGHT",
                }
            ]
    elif "p293-wvbd" in path:
        rows = [{"ward": "31"}]
    elif "igwz-8jzy" in path:
        rows = [{"area_numbe": "15", "community": "PORTAGE PARK"}]
    elif "nj4t-kc8j" in path:
        if "max(year)" in select:
            rows = [{"y": "2026"}]
        elif "count(distinct" in select:
            rows = [{"n": "1000"}]
        else:
            rows = [{"pin": PIN, "year": "2026", "class": "597", "township_name": "Jefferson"}]
    elif "x54s-btds" in path:
        rows = []
    elif "22u3-xenr" in path:  # violations
        if "$group" in request.url.params:
            rows = [{"violation_status": "OPEN", "n": "2", "last": "2024-05-01T00:00:00.000"}]
        elif "violation_status='OPEN'" in where and "id" in select.split(",")[0]:
            rows = [
                {
                    "id": "77",
                    "violation_code": "CN1",
                    "violation_description": "X",
                    "violation_status": "OPEN",
                    "violation_date": "2024-05-01T00:00:00.000",
                }
            ]
        else:
            rows = [{"n": "2"}]
    elif "ydr8-5enu" in path:
        rows = [{"n": "1"}] if "count" in select else []
    elif "v6vf-nfxy" in path:  # 311
        if "sr_type, count" in select and "street_number" in where:
            rows = [{"sr_type": "No Heat", "n": "5"}, {"sr_type": "Rare", "n": "2"}]
        elif "community_area, count" in select:
            rows = [{"community_area": "15", "n": "10"}]
        elif "sr_type, count" in select:
            rows = [{"sr_type": "Pothole", "n": "100"}]
        else:
            rows = [{"n": "7"}]
    elif "vrxf-vc4k" in path:
        rows = [{"_feature_id": "15", "area_numbe": "15"}]
    elif "s6ha-ppgi" in path:
        rows = [{"community_area_number": "15", "n": "2", "units": "40"}]
    elif "ijzp-q8t2" in path:
        rows = [
            {"year": "2024", "primary_type": "THEFT", "n": "10"},
            {"year": "2024", "primary_type": "BATTERY", "n": "4"},
            {"year": "2024", "primary_type": "NARCOTICS", "n": "3"},
        ]
    elif "crg5-4zyp" in path or "kc9i-wq85" in path or "7bzs-jsyj" in path:
        rows = [{"n": "0"}]
    return httpx.Response(200, json=rows)


@pytest.fixture
def live(monkeypatch):
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return _route(request)

    monkeypatch.setenv("SOCRATA_APP_TOKEN", "test-token")
    client.reset_settings()
    client.clear_cache()
    client.set_http_client(httpx.Client(transport=httpx.MockTransport(handler)))
    with override_mode(DataMode.LIVE):
        yield calls
    client.set_http_client(None)
    client.clear_cache()
    client.reset_settings()


def test_resolve_location_live(live):
    r = resolve_location(None, "5142 W Belmont Ave", timeout_seconds=5)
    assert r.status == "resolved"
    c = r.candidates[0]
    assert (c.building_id, c.pin14, c.ward, c.community_area.number) == (BID, PIN, 31, 15)
    assert r.source_mode == "live" and r.degraded is False
    assert all(h.status == "fresh" and h.last_ingested_at for h in r.data_health)
    assert all(req.headers.get("X-App-Token") == "test-token" for req in live)


def test_resolve_location_live_outside_chicago_makes_no_calls(live):
    r = resolve_location(None, "123 Main St, Evanston IL", timeout_seconds=5)
    assert r.status == "outside_chicago"
    assert live == []


def test_building_dossier_live(live):
    r = get_building_dossier(None, BID, PIN, timeout_seconds=5)
    b = r.building
    assert b.primary_address == "5142 W BELMONT AVE"
    assert b.violations_open == 2 and b.open_violations[0].source_record_id == "77"
    assert b.sr311_12m_by_type.counts == {"No Heat": 5}  # < 3 omitted (anti-retaliation)
    # a private individual's name is withheld everywhere in the result
    assert b.taxpayer_of_record.value is None
    assert "name withheld for privacy" in b.taxpayer_of_record.explanation
    assert r.parcel.taxpayer_of_record.value is None
    assert "DOEWRIGHT" not in r.model_dump_json().upper()
    assert r.parcel is not None and r.parcel.property_class == "597"
    assert r.source_mode == "live" and r.degraded is False
    viol = next(c for c in r.citations if c.dataset_key == "chi_building_violations")
    assert viol.record_ids == ["77"] and "id=77" in viol.url


def test_area_profile_live(live):
    r = get_area_profile(None, 15, timeout_seconds=5)
    p = r.profile
    assert p.community_area_name == "PORTAGE PARK"
    assert p.sr311_water_in_basement_12m == 7
    assert p.affordable_units == 40 and p.buildings_count == 1000
    assert p.violations_open_per_100_buildings == 0.2
    assert p.reporting_caveat
    assert {m.context_for for m in r.citywide_context} <= set(type(p).model_fields)
    assert r.source_mode == "live"


def test_area_crime_facts_live(live):
    r = get_area_crime_facts(None, 15, timeout_seconds=5)
    by = {(x.year, x.category): x.incidents for x in r.rows}
    assert by[(2024, "property")] == 10 and by[(2024, "violent")] == 4
    assert by[(2024, "other")] == 3
    assert r.caveat and r.source_mode == "live"


def test_live_cache(live):
    get_area_crime_facts(None, 15, timeout_seconds=5)
    n = len(live)
    get_area_crime_facts(None, 15, timeout_seconds=5)
    assert len(live) == n


def test_live_upstream_failure_is_error_value(monkeypatch):
    client.clear_cache()
    client.set_http_client(
        httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    )
    monkeypatch.setattr(client, "BACKOFF_SECONDS", 0)
    try:
        with override_mode(DataMode.LIVE):
            r = get_area_crime_facts(None, 15, timeout_seconds=5)
    finally:
        client.set_http_client(None)
    assert r.error.code == "upstream_error"


def test_crime_mapping():
    assert crime_category("homicide") == "violent"
    assert crime_category("MOTOR VEHICLE THEFT") == "property"
    assert crime_category("NEW TYPE") == "other"


# --------------------------------------------------------------------------- auto mode


def test_auto_uses_warehouse_when_fresh(serving_conn, live):
    with override_mode(DataMode.AUTO):
        r = get_area_crime_facts(serving_conn, 24, timeout_seconds=5)
    assert r.source_mode == "warehouse"
    assert live == []


def test_auto_falls_back_to_live_when_table_missing(serving_conn, live):
    serving_conn.execute(text("drop table serving.area_crime_facts"))
    with override_mode(DataMode.AUTO):
        r = get_area_crime_facts(serving_conn, 15, timeout_seconds=5)
    assert r.source_mode == "live"
    # the connection is still usable afterwards
    assert serving_conn.execute(text("select 1")).scalar() == 1


def test_auto_falls_back_to_live_when_stale(serving_conn, live):
    serving_conn.execute(
        text("update serving.dataset_health set status='stale' where dataset_key='chi_crimes'")
    )
    with override_mode(DataMode.AUTO):
        r = get_area_crime_facts(serving_conn, 24, timeout_seconds=5)
    assert r.source_mode == "live"


def test_warehouse_mode_tags_source(serving_conn):
    with override_mode(DataMode.WAREHOUSE):
        r = get_area_crime_facts(serving_conn, 24, timeout_seconds=5)
    assert r.source_mode == "warehouse"
