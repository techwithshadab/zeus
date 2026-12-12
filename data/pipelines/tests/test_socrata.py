from datetime import date, datetime

import pytest
import requests
from zeus_pipelines.ingest import datasets
from zeus_pipelines.ingest.socrata import (
    SocrataClient,
    SocrataError,
    TimeWindow,
    build_select,
    build_where,
    field_ref,
    flatten_row,
    page_params,
    raw_column_name,
    record_url,
    soql_literal,
)
from zeus_pipelines.ingest.windows import (
    add_months,
    initial_partition_keys,
    initial_window_start,
    month_window,
)


def test_soql_literal_formats():
    assert soql_literal(date(2025, 11, 1)) == "'2025-11-01T00:00:00'"
    assert soql_literal(datetime(2025, 11, 1, 13, 5, 9)) == "'2025-11-01T13:05:09'"
    assert soql_literal("2026-01-02T03:04:05.000Z") == "'2026-01-02T03:04:05.000'"
    assert soql_literal("O'Hare") == "'O''Hare'"


def test_field_ref_rejects_injection():
    assert field_ref(":updated_at") == ":updated_at"
    assert field_ref("created_date") == "created_date"
    with pytest.raises(ValueError):
        field_ref("x; drop table")


def test_build_where_combines_all_filters():
    w = build_where(
        "triad_name = 'City'",
        TimeWindow("created_date", date(2026, 1, 1), date(2026, 2, 1)),
        "last_modified_date",
        "2026-01-15T00:00:00.000",
    )
    assert w == (
        "(triad_name = 'City') AND "
        "(created_date >= '2026-01-01T00:00:00' AND created_date < '2026-02-01T00:00:00') AND "
        "(last_modified_date >= '2026-01-15T00:00:00.000')"
    )


def test_build_where_single_and_empty():
    assert build_where() is None
    assert build_where("a = 1") == "a = 1"
    assert build_where(incremental_field="x", incremental_value=None) is None
    assert build_where(window=TimeWindow("d", start=date(2021, 1, 1))) == (
        "d >= '2021-01-01T00:00:00'"
    )


def test_build_select_always_has_system_fields():
    cfg = datasets.get("chi_scofflaw")
    sel = build_select(cfg)
    assert sel.startswith(":id, :updated_at, record_id")
    unselected = datasets.DatasetConfig("k", "abcd-1234", "chicago", "t", ":id", 1)
    assert build_select(unselected) == ":*, *"


def test_page_params_orders_by_row_id():
    p = page_params(":id, a", "a > 1", 1000, 3000)
    assert p == {
        "$select": ":id, a",
        "$order": ":id",
        "$limit": "1000",
        "$offset": "3000",
        "$where": "a > 1",
    }
    assert "$where" not in page_params(":id", None, 10, 0)


def test_flatten_row():
    row = {
        ":id": "row-abc",
        ":updated_at": "2026-01-01T00:00:00.000Z",
        ":created_at": "x",
        ":@computed_region_abc": "5",
        "permit_": "100",
        "location": {"latitude": "41.9", "longitude": "-87.6"},
        "duplicate": False,
        "n": 3,
    }
    out = flatten_row(row, "2026-12-12T00:00:00+00:00")
    assert out["_socrata_id"] == "row-abc"
    assert out["_socrata_updated_at"] == "2026-01-01T00:00:00.000Z"
    assert "permit" in out and "permit_" not in out
    assert out["location"] == '{"latitude":"41.9","longitude":"-87.6"}'
    assert out["duplicate"] == "false"
    assert out["n"] == "3"
    assert ":created_at" not in out and not any(k.startswith(":@") for k in out)
    assert out["_ingested_at"] == "2026-12-12T00:00:00+00:00"


def test_raw_column_name():
    assert raw_column_name(":id") == "_socrata_id"
    assert raw_column_name("permit_") == "permit"
    assert raw_column_name("_socrata_id") == "_socrata_id"


def test_record_url():
    assert record_url("data.cityofchicago.org", "v6vf-nfxy", "sr_number", "SR1") == (
        "https://data.cityofchicago.org/resource/v6vf-nfxy.json?sr_number=SR1"
    )


class _Resp:
    def __init__(self, status, payload=None):
        self.status_code = status
        self._payload = payload
        self.text = str(payload)

    def json(self):
        return self._payload


class _Session:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.headers = {}

    def get(self, url, params=None, timeout=None):
        self.calls.append(params)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_client_pages_until_short_page_and_sends_token():
    s = _Session([_Resp(200, [{"a": 1}, {"a": 2}]), _Resp(200, [{"a": 3}])])
    c = SocrataClient("example.org", "tok", session=s, sleep=lambda _: None)
    pages = list(c.iter_pages("abcd-1234", ":id", None, page_size=2))
    assert [len(p) for p in pages] == [2, 1]
    assert [p["$offset"] for p in s.calls] == ["0", "2"]
    assert s.headers["X-App-Token"] == "tok"


def test_client_keyset_paging_uses_where_not_offset():
    s = _Session([_Resp(200, [{"pin": "1"}, {"pin": "2"}]), _Resp(200, [{"pin": "3"}])])
    c = SocrataClient("example.org", None, session=s, sleep=lambda _: None)
    pages = list(c.iter_pages("abcd-1234", "pin", "year = 2026", 2, keyset_field="pin"))
    assert [len(p) for p in pages] == [2, 1]
    assert "$offset" not in s.calls[0] and s.calls[0]["$order"] == "pin"
    assert s.calls[0]["$where"] == "year = 2026"
    assert s.calls[1]["$where"] == "(year = 2026) AND (pin > '2')"


def test_client_retries_with_backoff_then_succeeds():
    sleeps = []
    s = _Session([_Resp(429, "slow down"), requests.ConnectionError(), _Resp(200, [])])
    c = SocrataClient("example.org", None, session=s, sleep=sleeps.append)
    assert c.query("abcd-1234", {}) == []
    assert sleeps == [2.0, 4.0]
    assert "X-App-Token" not in s.headers


def test_client_does_not_retry_client_errors():
    s = _Session([_Resp(400, {"message": "bad"})])
    c = SocrataClient("example.org", None, session=s, sleep=lambda _: None)
    with pytest.raises(SocrataError):
        c.query("abcd-1234", {})


def test_client_gives_up_after_max_retries():
    s = _Session([_Resp(503)] * 3)
    c = SocrataClient("example.org", None, session=s, sleep=lambda _: None, max_retries=2)
    with pytest.raises(SocrataError, match="after 2 retries"):
        c.query("abcd-1234", {})


def test_windows():
    cfg311 = datasets.get("chi_311")
    crimes = datasets.get("chi_crimes")
    today = date(2026, 12, 12)
    assert initial_window_start(cfg311, today) == date(2025, 11, 1)
    assert initial_window_start(crimes, today) == date(2021, 1, 1)
    assert initial_window_start(datasets.get("chi_scofflaw"), today) is None
    keys = initial_partition_keys(cfg311, today)
    assert keys[0] == "2025-11-01" and keys[-1] == "2026-12-01" and len(keys) == 14
    assert len(initial_partition_keys(crimes, today)) == 72
    w = month_window(cfg311, date(2026, 12, 1))
    assert (w.field, w.start, w.end) == ("created_date", date(2026, 12, 1), date(2027, 1, 1))
    assert add_months(date(2026, 1, 31), -2) == date(2025, 11, 1)


def test_registry_is_consistent():
    keys = [d.key for d in datasets.DATASETS]
    assert len(keys) == len(set(keys)) == 14
    for d in datasets.DATASETS:
        if d.select and d.id_field != ":id":
            assert d.id_field in d.select, d.key
        if d.partitioning:
            assert d.partitioning.field in d.select, d.key
            assert d.strategy == "append_supersede"
    # record ids promised to the data-tools workstream (contracts §3.1)
    assert datasets.get("chi_building_violations").id_field == "id"
    assert datasets.get("chi_building_permits").id_field == "id"
    assert datasets.get("chi_crimes").id_field == "id"
    assert datasets.get("chi_311").id_field == "sr_number"
