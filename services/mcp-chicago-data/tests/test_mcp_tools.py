import pytest
from fastmcp import Client
from starlette.testclient import TestClient
from zeus_mcp_chicago import server

EXPECTED_TOOLS = {
    "resolve_location",
    "get_building_dossier",
    "get_area_profile",
    "get_area_crime_facts",
    "query_dataset",
    "list_dataset_health",
    "get_insurance_providers",
}


async def test_tool_listing_and_descriptions():
    async with Client(server.mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
    assert EXPECTED_TOOLS <= set(tools)
    crime = tools["get_area_crime_facts"].description
    assert "ONLY when the resident explicitly asks about crime or safety" in crime
    assert "Never compare areas" in crime
    assert 'NEVER "owner"' in tools["get_building_dossier"].description
    assert "NEVER rank" in tools["get_area_profile"].description
    assert "LAST RESORT" in tools["query_dataset"].description
    ins = tools["get_insurance_providers"].description
    assert "ordered by" in ins and "market share" in ins
    assert "Never recommend" in ins and '"best"' in ins
    assert "personal quote" in ins and "1.00 = the national average" in ins
    for name in EXPECTED_TOOLS:
        t = tools[name]
        assert "Do NOT" in t.description or "Never" in t.description, name
        schema = t.output_schema
        assert schema["type"] == "object" and "anyOf" in schema  # result | {error}
        assert t.annotations.read_only_hint is True


@pytest.fixture
def mcp_db(serving_engine):
    server.set_engine(serving_engine)
    yield
    server.set_engine(None)


async def test_tools_call_through_to_zeus_data(mcp_db):
    async with Client(server.mcp) as client:
        r = await client.call_tool("resolve_location", {"query": "1234 N Example Ave"})
        assert r.structured_content["status"] == "resolved"
        assert r.structured_content["candidates"][0]["building_id"] == "1701100001"

        d = await client.call_tool("get_building_dossier", {"building_id": "1701100001"})
        tor = d.structured_content["building"]["taxpayer_of_record"]
        assert tor["label"] == "Taxpayer of record"

        crime = await client.call_tool("get_area_crime_facts", {"community_area_number": 24})
        assert crime.structured_content["caveat"]

        err = await client.call_tool("get_building_dossier", {"building_id": "9999999999"})
        assert err.structured_content["error"]["code"] == "not_found"
        assert set(err.structured_content) == {"error"}

        ins = await client.call_tool("get_insurance_providers", {})
        assert ins.structured_content["providers"][0]["insurer_name"] == "Example Mutual"
        assert ins.structured_content["ordering_rule"].endswith("not a recommendation")

        rejected = await client.call_tool("query_dataset", {"dataset_key": "chi_crimes"})
        assert rejected.structured_content["error"]["code"] == "dataset_not_allowed"


def test_http_app_keeps_bearer_auth_and_healthz(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:1/x")
    monkeypatch.setenv("APP_SECRET_KEY", "a" * 40)
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "b" * 40)
    with TestClient(server.create_app()) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        assert client.post("/mcp", json={}).status_code == 401
