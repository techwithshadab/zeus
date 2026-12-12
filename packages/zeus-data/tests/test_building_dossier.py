import json

import pytest
from sqlalchemy import text
from zeus_data import BuildingDossierResult, ErrorResult, get_building_dossier


def test_dossier_with_parcel(serving_conn):
    r = get_building_dossier(serving_conn, "1701100001", "17011000010000")
    assert isinstance(r, BuildingDossierResult)
    b = r.building
    assert b.primary_address == "1234 N EXAMPLE AVE"
    assert b.violations_open == 2
    assert b.open_violations[0].source_record_id == "6100001"
    # Labelled, never "owner"
    assert b.taxpayer_of_record.label == "Taxpayer of record"
    assert b.taxpayer_of_record.value == "EXAMPLE PROPERTY HOLDINGS LLC"
    assert "not necessarily the deeded owner" in b.taxpayer_of_record.explanation
    assert r.parcel is not None and r.parcel.taxpayer_of_record.label == "Taxpayer of record"
    assert r.parcel.pin14 == "17011000010000"
    dumped = json.dumps(r.model_dump(mode="json")).lower()
    assert '"owner"' not in dumped and "owner_name" not in dumped
    # 311 is labelled and keeps stored counts
    assert b.sr311_12m_by_type.counts == {
        "No Heat": 5,
        "Building Violation": 4,
        "Rodent Baiting/Rat Complaint": 3,
    }
    assert "fewer than 3" in b.sr311_12m_by_type.note
    assert r.degraded is False


def test_citations_carry_record_ids_and_urls(serving_conn):
    r = get_building_dossier(serving_conn, "1701100001")
    by_key = {c.dataset_key: c for c in r.citations}
    v = by_key["chi_building_violations"]
    assert v.dataset_id == "22u3-xenr"
    assert v.record_ids == ["6100001", "6100002"]
    assert v.as_of is not None
    p = by_key["chi_building_permits"]
    assert p.record_ids == ["3200001"]
    assert p.url == "https://data.cityofchicago.org/resource/ydr8-5enu.json?id=3200001"
    assert {h.dataset_key for h in r.data_health} >= {"chi_311", "cc_parcel_addresses"}


def test_sr311_small_counts_are_never_shown(serving_conn):
    r = get_building_dossier(serving_conn, "1432200002")
    counts = r.building.sr311_12m_by_type.counts
    assert counts == {"Street Light Out": 7}
    assert "Water in Basement" not in counts


def test_dashes_accepted_and_missing_parcel_is_a_message(serving_conn):
    r = get_building_dossier(serving_conn, "14-32-200-002", "14-32-200-002-9999")
    assert isinstance(r, BuildingDossierResult)
    assert r.parcel is None and "No Assessor parcel record" in r.message


def test_degraded_propagates(serving_conn):
    serving_conn.execute(
        text("update serving.dataset_health set status='degraded' where dataset_key='chi_311'")
    )
    r = get_building_dossier(serving_conn, "1701100001")
    assert r.degraded is True


@pytest.mark.parametrize(
    ("bid", "pin", "code"),
    [
        ("123", None, "invalid_input"),
        ("1701100001", "1432200002100", "invalid_input"),
        ("1701100001", "14322000021001", "invalid_input"),  # pin of another building
        ("9999999999", None, "not_found"),
    ],
)
def test_errors(serving_conn, bid, pin, code):
    r = get_building_dossier(serving_conn, bid, pin)
    assert isinstance(r, ErrorResult)
    assert r.error.code == code
