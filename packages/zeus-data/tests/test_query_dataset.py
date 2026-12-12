"""query_dataset with httpx mocked (no network)."""

import httpx
import pytest
from pydantic import SecretStr
from zeus_core.settings import SocrataSettings
from zeus_data import ErrorResult, QueryDatasetResult, query_dataset
from zeus_data.registry import LIVE_QUERY_ALLOWLIST


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _settings(**kw) -> SocrataSettings:
    return SocrataSettings(**kw)


def test_success_is_always_live_and_degraded():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = request.url
        seen["token"] = request.headers.get("x-app-token")
        return httpx.Response(200, json=[{"sr_number": "SR1"}, {"sr_number": "SR2"}])

    r = query_dataset(
        None,
        "chi_311",
        where="sr_type = 'No Heat'",
        select="sr_number",
        limit=10,
        socrata=_settings(socrata_app_token=SecretStr("tok")),
        http=_client(handler),
    )
    assert isinstance(r, QueryDatasetResult)
    assert r.live is True and r.degraded is True
    assert r.row_count == 2 and r.limit == 10
    assert seen["url"].host == "data.cityofchicago.org"
    assert seen["url"].path == "/resource/v6vf-nfxy.json"
    assert seen["url"].params["$where"] == "sr_type = 'No Heat'"
    assert seen["url"].params["$limit"] == "10"
    assert seen["token"] == "tok"  # noqa: S105
    assert r.citations[0].dataset_id == "v6vf-nfxy"
    assert r.data_health == []
    dumped = r.model_dump(mode="json")
    assert dumped["degraded"] is True and dumped["live"] is True


@pytest.mark.parametrize(("asked", "applied"), [(500, 50), (0, 1), (-3, 1), (None, 50), (7, 7)])
def test_limit_is_clamped(asked, applied):
    seen = {}

    def handler(request):
        seen["limit"] = request.url.params["$limit"]
        return httpx.Response(200, json=[{"i": i} for i in range(80)])

    r = query_dataset(None, "chi_building_permits", limit=asked, http=_client(handler))
    assert seen["limit"] == str(applied)
    assert r.limit == applied
    assert r.row_count <= applied


def test_cook_county_domain_from_settings():
    seen = {}

    def handler(request):
        seen["host"] = request.url.host
        return httpx.Response(200, json=[])

    query_dataset(
        None,
        "cc_parcel_universe",
        socrata=_settings(cook_county_socrata_domain="example.test"),
        http=_client(handler),
    )
    assert seen["host"] == "example.test"


@pytest.mark.parametrize("key", ["not_a_dataset", "chi_crimes", "cc_parcel_addresses", ""])
def test_allowlist_rejection(key):
    def handler(request):  # pragma: no cover — must never be called
        raise AssertionError("no HTTP call for a rejected dataset")

    r = query_dataset(None, key, http=_client(handler))
    assert isinstance(r, ErrorResult)
    assert r.error.code == "dataset_not_allowed"
    assert key not in LIVE_QUERY_ALLOWLIST


def test_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    r = query_dataset(None, "chi_311", http=_client(handler), timeout_seconds=2)
    assert isinstance(r, ErrorResult) and r.error.code == "timeout"


def test_bad_soql_and_upstream_errors():
    bad = query_dataset(
        None,
        "chi_311",
        where="nonsense ===",
        http=_client(lambda req: httpx.Response(400, json={"message": "Could not parse SoQL"})),
    )
    assert isinstance(bad, ErrorResult) and bad.error.code == "invalid_query"
    assert "Could not parse" in bad.error.message
    down = query_dataset(None, "chi_311", http=_client(lambda req: httpx.Response(503)))
    assert isinstance(down, ErrorResult) and down.error.code == "upstream_error"


def test_overlong_clause_rejected():
    r = query_dataset(None, "chi_311", where="a" * 2000, http=_client(lambda req: None))
    assert isinstance(r, ErrorResult) and r.error.code == "invalid_input"


def test_health_reported_when_connection_given(serving_conn):
    r = query_dataset(
        serving_conn, "chi_311", http=_client(lambda req: httpx.Response(200, json=[]))
    )
    assert [h.dataset_key for h in r.data_health] == ["chi_311"]
    assert r.degraded is True  # even though the ingested copy is fresh
