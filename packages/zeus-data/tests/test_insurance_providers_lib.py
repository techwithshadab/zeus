from zeus_data import get_insurance_providers
from zeus_data.models import ErrorResult, InsuranceProvidersResult


def test_ordered_by_market_share_with_rule_and_live_envelope(serving_conn):
    r = get_insurance_providers(serving_conn)
    assert isinstance(r, InsuranceProvidersResult)
    assert r.line == "homeowners"
    assert [p.insurer_name for p in r.providers] == ["Example Mutual", "Sample Casualty Group"]
    assert [p.rank_by_market_share for p in r.providers] == [1, 2]
    assert r.ordering_rule == "By Illinois market share (NAIC 2025); not a recommendation"
    assert r.live is True and r.degraded is True


def test_unknowns_stay_null_and_complaint_index_keeps_year_and_source(serving_conn):
    r = get_insurance_providers(serving_conn, "homeowners")
    em, sc = r.providers
    assert em.products.renters is True and em.products.ho3 is None
    assert em.complaint_index == 0.85 and em.complaint_index_year == 2025
    assert em.complaint_source_url
    assert sc.complaint_index is None and sc.average_premium_usd is None
    assert sc.writes_new_policies_il == "unknown"
    assert all(v is None for v in sc.products.model_dump().values())


def test_expired_rows_flagged_and_health_stale(serving_conn):
    r = get_insurance_providers(serving_conn)
    assert [p.expired for p in r.providers] == [False, True]
    assert r.data_health[0].dataset_key == "insurance_providers"
    assert r.data_health[0].status == "stale"


def test_citations_are_deduplicated_and_trust_is_sanitised(serving_conn):
    r = get_insurance_providers(serving_conn)
    urls = [c.url for c in r.citations]
    assert len(urls) == len(set(urls))
    assert "https://content.naic.org/example-market-share.pdf" in urls
    odd = next(s for s in r.providers[0].sources if s.url.endswith("/x"))
    assert odd.trust_level == "web"


def test_renters_without_official_ranking_and_bad_line(serving_conn):
    r = get_insurance_providers(serving_conn, "renters")
    assert isinstance(r, ErrorResult) and r.error.code == "not_found"
    assert "renters" in r.error.message
    bad = get_insurance_providers(serving_conn, "auto")
    assert isinstance(bad, ErrorResult) and bad.error.code == "invalid_input"
