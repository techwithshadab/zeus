"""Street-name aliases ("LA SALLE" / "LASALLE", Lake Shore → DuSable Lake Shore, King Dr, ...)
on both the warehouse and the live path (fake portal), plus the canonicalisation itself."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import text
from zeus_core.settings import DataMode
from zeus_data import resolve_location
from zeus_data.modes import override_mode
from zeus_data.realtime import client
from zeus_data.realtime.common import address_key, soql_match_components, soql_match_string
from zeus_data.street_names import canonical_address, canonical_name, street_variants


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("121 N LASALLE ST", "121 N LA SALLE ST"),
        ("1 N DEKOVEN ST", "1 N DE KOVEN ST"),
        ("600 N MCCLURG CT", "600 N MC CLURG CT"),
        ("1000 W OBRIEN ST", "1000 W O BRIEN ST"),
        ("1000 N LAKE SHORE DR", "1000 N DUSABLE LAKE SHORE DR"),
        ("1000 N DU SABLE LAKE SHORE DR", "1000 N DUSABLE LAKE SHORE DR"),
        ("500 E KING DR", "500 E DR MARTIN LUTHER KING JR DR"),
        ("500 E MLK DR", "500 E MARTIN LUTHER KING DR"),
        ("3500 W SAINT LOUIS AVE", "3500 W ST LOUIS AVE"),
    ],
)
def test_aliases_share_one_canonical_key(a, b):
    assert canonical_address(a) == canonical_address(b)
    assert b in street_variants(a) or canonical_address(b) in map(
        canonical_address, street_variants(a)
    )


def test_distinct_streets_stay_distinct():
    assert canonical_address("121 N LASALLE ST") != canonical_address("121 N LARAMIE AVE")
    assert canonical_address("121 N LASALLE ST") != canonical_address("123 N LASALLE ST")
    assert canonical_name("KINGSBURY") == "KINGSBURY"
    assert street_variants("5142 W BELMONT AVE") == ["5142 W BELMONT AVE"]


def test_variants_keep_the_given_spelling_first_and_are_bounded():
    v = street_variants("121 N LASALLE ST")
    assert v[0] == "121 N LASALLE ST" and "121 N LA SALLE ST" in v
    assert len(street_variants("500 E KING DR")) <= 8


def test_city_record_matchers_try_every_spelling():
    k = address_key("121 N LASALLE ST")
    where = soql_match_components([k])
    assert "street_name in ('LASALLE', 'LA SALLE')" in where
    assert "'LA SALLE ST'" in soql_match_components([k], name_has_type=True)
    assert "'121 N LA SALLE'" in soql_match_string("address", [k])


# --------------------------------------------------------------------------- warehouse
def test_warehouse_resolves_lasalle_stored_as_la_salle(serving_conn):
    serving_conn.execute(
        text(
            "insert into serving.address_index (address_id, normalized_address, street_number, "
            "street_dir, street_name, street_type, unit, zip, lat, lon, geom, building_id, pin14, "
            "ward, community_area_number, community_area_name, census_tract, match_confidence, "
            "data_as_of) select 'A-LS', '121 N LA SALLE ST', '121', 'N', 'LA SALLE', 'ST', null, "
            "'60602', lat, lon, geom, '1709400001', '17094000010000', 42, 32, 'LOOP', "
            "census_tract, 1.0, data_as_of from serving.address_index where address_id = 'A-0001'"
        )
    )
    for q in ("121 N LaSalle St", "121 N La Salle Street", "121 North LaSalle St, Chicago, IL"):
        r = resolve_location(serving_conn, q)
        assert r.status == "resolved", q
        assert r.candidates[0].address_id == "A-LS"
        assert r.candidates[0].confidence == 1.0


# --------------------------------------------------------------------------- live (fake portal)
LS_POINT = {
    "objectid": "9",
    "cmpaddabrv": "121 N LA SALLE ST",
    "add_number": "121",
    "post_code": "60602",
    "lat": "41.8834",
    "long": "-87.6323",
    "pin": "17094000010000",
}


@pytest.fixture
def lasalle_portal(monkeypatch):
    calls: list[tuple[str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        ds = request.url.path.rsplit("/", 1)[-1].removesuffix(".json")
        p = dict(request.url.params)
        calls.append((ds, p))
        where = p.get("$where", "")
        if ds == "78yw-iddh":  # address points: only the County's split spelling exists
            hit = "cmpaddabrv in (" in where and "'121 N LA SALLE ST'" in where
            return httpx.Response(200, json=[LS_POINT] if hit else [])
        if ds == "p293-wvbd":
            return httpx.Response(200, json=[{"ward": "42"}])
        if ds == "igwz-8jzy":
            return httpx.Response(200, json=[{"area_numbe": "32", "community": "LOOP"}])
        return httpx.Response(200, json=[])

    monkeypatch.delenv("SOCRATA_APP_TOKEN", raising=False)
    client.reset_settings()
    client.clear_cache()
    client.set_http_client(httpx.Client(transport=httpx.MockTransport(handler)))
    with override_mode(DataMode.LIVE):
        yield calls
    client.set_http_client(None)
    client.clear_cache()
    client.reset_settings()


def test_live_queries_portal_with_every_spelling(lasalle_portal):
    r = resolve_location(None, "121 N LaSalle St", timeout_seconds=5)
    assert r.status == "resolved"
    c = r.candidates[0]
    assert (c.normalized_address, c.ward, c.community_area.name) == (
        "121 N LA SALLE ST",
        42,
        "LOOP",
    )
    points = [p["$where"] for ds, p in lasalle_portal if ds == "78yw-iddh"]
    assert "cmpaddabrv in ('121 N LASALLE ST', '121 N LA SALLE ST')" in points[0]


def test_live_variant_literals_are_escaped(lasalle_portal):
    resolve_location(None, "1000 W O'Brien St", timeout_seconds=5)
    wheres = [p.get("$where", "") for _, p in lasalle_portal]
    assert any("'1000 W O BRIEN ST'" in w and "'1000 W OBRIEN ST'" in w for w in wheres)
    assert not any("O'BRIEN" in w for w in wheres)
