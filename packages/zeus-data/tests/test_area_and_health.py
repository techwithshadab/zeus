from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from zeus_data import (
    CRIME_CAVEAT,
    AreaCrimeFactsResult,
    AreaProfileResult,
    DatasetHealthResult,
    ErrorResult,
    get_area_crime_facts,
    get_area_profile,
    list_dataset_health,
)


def test_area_profile_with_citywide_context(serving_conn):
    r = get_area_profile(serving_conn, 24)
    assert isinstance(r, AreaProfileResult)
    assert r.profile.community_area_name == "WEST TOWN"
    assert r.profile.sr311_12m_top_types[0].sr_type == "Graffiti Removal Request"
    assert r.profile.reporting_caveat
    ctx = {m.metric: m.context_for for m in r.citywide_context}
    assert ctx == {
        "violations_open_per_100_buildings": "violations_open_per_100_buildings",
        "sr311_water_in_basement_12m_per_area_median": "sr311_water_in_basement_12m",
    }
    dumped = r.model_dump_json().lower()
    for banned in ("crime", "rank", "safe"):
        assert banned not in dumped
    assert r.degraded is False
    assert {c.dataset_key for c in r.citations} >= {"chi_311", "chi_affordable_rental"}


def test_area_profile_default_caveat_and_degraded(serving_conn):
    serving_conn.execute(
        text("update serving.dataset_health set status='stale' where dataset_key='chi_311'")
    )
    r = get_area_profile(serving_conn, 7)
    assert r.profile.reporting_caveat  # null in the row -> fixed default text
    assert r.degraded is True


@pytest.mark.parametrize(
    ("n", "code"), [(0, "invalid_input"), (78, "invalid_input"), (1, "not_found")]
)
def test_area_profile_errors(serving_conn, n, code):
    r = get_area_profile(serving_conn, n)
    assert isinstance(r, ErrorResult) and r.error.code == code


def test_crime_facts_have_fixed_caveat(serving_conn):
    r = get_area_crime_facts(serving_conn, 24)
    assert isinstance(r, AreaCrimeFactsResult)
    assert r.caveat == CRIME_CAVEAT
    assert "not rank, compare" in r.caveat
    assert r.cpd_data_url.endswith("/d/ijzp-q8t2")
    this_year = datetime.now(UTC).year
    assert {row.year for row in r.rows} == {this_year, this_year - 1}
    assert all(row.is_year_to_date == (row.year == this_year) for row in r.rows)
    assert [c.dataset_key for c in r.citations] == ["chi_crimes", "chi_community_areas"]


def test_crime_facts_degraded_and_missing(serving_conn):
    serving_conn.execute(
        text("update serving.dataset_health set status='stale' where dataset_key='chi_crimes'")
    )
    assert get_area_crime_facts(serving_conn, 24).degraded is True
    missing = get_area_crime_facts(serving_conn, 7)
    assert isinstance(missing, ErrorResult) and missing.error.code == "not_found"


def test_list_dataset_health(serving_conn):
    r = list_dataset_health(serving_conn)
    assert isinstance(r, DatasetHealthResult)
    assert len(r.datasets) == 14
    assert r.degraded is False
    serving_conn.execute(
        text("update serving.dataset_health set status='stale' where dataset_key='chi_scofflaw'")
    )
    assert list_dataset_health(serving_conn).degraded is True


def test_database_errors_become_error_values(serving_conn):
    serving_conn.execute(text("drop table serving.dataset_health"))
    r = list_dataset_health(serving_conn)
    assert isinstance(r, ErrorResult)
    assert r.error.code == "database_error"
    assert "dataset_health" not in r.error.message  # no SQL / internals leaked


def test_statement_timeout_becomes_timeout_error(serving_conn, monkeypatch):
    import zeus_data.health as health

    real = health.apply_statement_timeout

    def slow(conn, seconds):
        real(conn, 0.05)
        conn.execute(text("select pg_sleep(1)"))

    monkeypatch.setattr(health, "apply_statement_timeout", slow)
    r = list_dataset_health(serving_conn, timeout_seconds=0.05)
    assert isinstance(r, ErrorResult) and r.error.code == "timeout"


def test_readonly_engine_rejects_writes(serving_engine):
    from sqlalchemy.exc import DBAPIError
    from zeus_data import create_readonly_engine, read_connection

    ro = create_readonly_engine(serving_engine.url.render_as_string(hide_password=False))
    try:
        with read_connection(ro) as conn:
            assert list_dataset_health(conn).degraded is False
            with pytest.raises(DBAPIError, match="read-only"):
                conn.execute(text("delete from serving.dataset_health"))
    finally:
        ro.dispose()
