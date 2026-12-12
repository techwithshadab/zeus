"""Insurance providers refresher: deterministic parsing over recorded payloads (no network)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
from zeus_pipelines import insurance_providers as ip

NOW = datetime(2026, 12, 12, tzinfo=UTC)
FX = json.loads(
    (Path(__file__).parent / "fixtures" / "insurance_providers_payloads.json").read_text()
)
REPORT = FX["naic_extract"]["results"][0]["raw_content"]
REPORT_URL = FX["naic_extract"]["results"][0]["url"]


def test_parses_illinois_homeowners_top10_from_recorded_naic_text():
    rows = ip.parse_state_line_table(REPORT, "Illinois")
    assert [r.rank for r in rows] == list(range(1, 11))
    assert (rows[0].group_code, rows[0].naic_name, rows[0].share_pct) == (
        "176",
        "STATE FARM GRP",
        33.68,
    )
    assert (rows[2].naic_name, rows[2].share_pct) == ("COUNTRY INS & FIN SERV GRP", 7.79)
    assert rows[-1].cumulative_pct == 84.22
    assert ip.report_year(REPORT) == 2025


def test_other_states_and_other_sections_are_not_mixed_in():
    idaho = ip.parse_state_line_table(REPORT, "Idaho")
    assert idaho[0].naic_name == "LIBERTY MUT GRP"
    assert ip.parse_state_line_table(REPORT, "Illinois")[0].share_pct != 9.99  # commercial line
    assert ip.parse_state_line_table(REPORT, "Ohio") == []


def test_inconsistent_or_missing_table_yields_nothing():
    broken = REPORT.replace("% 47.95 % 14.27", "% 47.95 % 19.27")  # cumulative no longer adds up
    assert ip.parse_state_line_table(broken, "Illinois") == []
    assert ip.parse_state_line_table("no tables here", "Illinois") == []


def test_picks_newest_official_report_and_rejects_other_domains():
    url, title = ip.pick_market_share_report(FX["naic_search"])
    assert url == REPORT_URL and title.startswith("2025")
    fake = {
        "results": [{"url": "https://blog.example/msr-pb-2026.pdf", "title": "2026 Market Share"}]
    }
    assert ip.pick_market_share_report(fake) is None


def test_market_share_rows_are_neutral_and_sourced():
    rows = ip.build_market_share_rows(
        "homeowners", ip.parse_state_line_table(REPORT), REPORT_URL, "NAIC MSR", 2025, NOW
    )
    assert len(rows) == 10
    sf = rows[0]
    assert sf.insurer_name == "State Farm" and sf.official_site_url == "https://www.statefarm.com/"
    assert sf.market_share_year == 2025 and sf.market_share_source_url == REPORT_URL
    assert sf.average_premium_usd is None and sf.complaint_index is None  # never estimated
    assert sf.writes_new_policies_il == "unknown"
    assert all(v is None for v in sf.products.values())
    assert sf.sources[0]["trust_level"] == "official" and sf.expires_at > NOW
    for r in rows:
        assert "?" not in (r.official_site_url or "")  # no tracking/affiliate parameters
    # an unofficial market-share source is refused outright
    assert (
        ip.build_market_share_rows(
            "homeowners", ip.parse_state_line_table(REPORT), "https://x.example/a.pdf", "", 2025
        )
        == []
    )


def test_products_only_from_insurers_own_product_pages():
    pages = FX["statefarm_extract"]["results"]
    products, evidence, writes_new = ip.derive_products(pages, "statefarm.com")
    assert products["renters"] is True and products["ho6_condo"] is True
    assert products["ho3"] is None and products["sewer_backup_endorsement"] is None  # not stated
    assert writes_new == "unknown"
    assert all(e["url"].startswith("https://www.statefarm.com/") and e["quote"] for e in evidence)
    # the same text on another domain, or on an educational page, proves nothing
    assert ip.derive_products(pages, "allstate.com")[0] == dict.fromkeys(ip.PRODUCT_KEYS)
    edu = [
        {
            "url": "https://www.statefarm.com/simple-insights/x",
            "raw_content": pages[0]["raw_content"],
        }
    ]
    assert ip.derive_products(edu, "statefarm.com")[0] == dict.fromkeys(ip.PRODUCT_KEYS)


def test_sewer_backup_and_ho_forms_need_explicit_offer_and_no_negation():
    page = lambda t: [{"url": "https://www.example-ins.com/home", "raw_content": t}]  # noqa: E731
    p, ev, _ = ip.derive_products(
        page("You can add water backup coverage to your policy. We offer HO-3 policies."),
        "example-ins.com",
    )
    assert p["sewer_backup_endorsement"] is True and p["ho3"] is True
    assert any(e["field"] == "products.sewer_backup_endorsement" for e in ev)
    p, _, _ = ip.derive_products(
        page("Sewer backup coverage is not available in all states. Sewer backup is excluded."),
        "example-ins.com",
    )
    assert p["sewer_backup_endorsement"] is None
    _, _, writes = ip.derive_products(
        page("We are not accepting new homeowners policies in Illinois at this time."),
        "example-ins.com",
    )
    assert writes == "no"


def test_never_calls_anything_best_or_parses_ratings():
    rows = ip.build_market_share_rows(
        "homeowners", ip.parse_state_line_table(REPORT), REPORT_URL, "NAIC", 2025, NOW
    )
    blob = json.dumps([r.__dict__ for r in rows], default=str).lower()
    assert "best" not in blob and "recommend" not in blob


def test_pick_product_urls_keeps_homepage_and_product_pages_only():
    urls = ip.pick_product_urls(FX["statefarm_search"], ip.INSURERS["176"])
    assert urls[0] == "https://www.statefarm.com/"
    assert all("simple-insights" not in u and "newsroom" not in u for u in urls)


def test_renters_line_has_no_official_ranking_and_makes_no_calls():
    def handler(request):  # pragma: no cover — must not be called
        raise AssertionError("no network for renters")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert ip.fetch_market_share(client, "k", "renters") == []


def test_fetch_market_share_end_to_end_with_mocked_tavily():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        assert request.headers["Authorization"] == "Bearer k"
        body = json.loads(request.content)
        if request.url.path == "/search":
            assert body["include_domains"] == list(ip.OFFICIAL_DOMAINS)
            return httpx.Response(200, json=FX["naic_search"])
        assert body["urls"] == [REPORT_URL]
        return httpx.Response(200, json=FX["naic_extract"])

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        rows = ip.fetch_market_share(client, "k", "homeowners")
    assert calls == ["/search", "/extract"]
    assert [r.insurer_name for r in rows][:3] == ["State Farm", "Allstate", "COUNTRY Financial"]


def test_extract_rechecks_allowlist():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "results": [
                    {"url": "https://evil.example/x", "raw_content": "HO-3"},
                    {"url": "https://www.statefarm.com/a", "raw_content": "ok"},
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        got = ip.tavily_extract(
            client,
            "k",
            ["https://www.statefarm.com/a", "https://evil.example/x"],
            ["statefarm.com"],
        )
    assert [g["url"] for g in got] == ["https://www.statefarm.com/a"]


REGRESSIONS = [
    # Each of these produced a false "True" in the first real run and must not any more.
    (  # local agent subdomain with agent tracking codes
        "https://agents.farmers.com/ca/poway/x",
        "[Condo](https://www.farmers.com/home/condo-insurance/?Agent_Code=1)",
        "farmers.com",
    ),
    (  # another state's page
        "https://www.farmers.com/pennsylvania/home-insurance",
        "We offer HO-3 policies. You can add sewer backup coverage.",
        "farmers.com",
    ),
    (  # image links
        "https://www.travelers.com/home",
        "![Renters Insurance](https://www.travelers.com/i/renters_icons.png)",
        "travelers.com",
    ),
    (  # educational pages
        "https://www.libertymutual.com/insurance-resources/property/x",
        "Sewer backups are excluded unless you add this optional coverage.",
        "libertymutual.com",
    ),
    (
        "https://www.countryfinancial.com/en/planning/common-topics/x.html",
        "| Sewer and drain backup | Water backup endorsement |",
        "countryfinancial.com",
    ),
    (  # "purchased limit" is not an offer
        "https://www.amfam.com/insurance/home",
        "If a sewer backup floods your basement, you are covered up to the purchased limit.",
        "amfam.com",
    ),
]


def test_regressions_from_first_real_run_yield_nothing():
    for url, content, domain in REGRESSIONS:
        products, evidence, _ = ip.derive_products([{"url": url, "raw_content": content}], domain)
        assert products == dict.fromkeys(ip.PRODUCT_KEYS), url
        assert evidence == []


def test_link_evidence_drops_tracking_parameters():
    link = "[Renters](https://www.usaa.com/insurance/property/renters/?wa_ref=pub)"
    _, evidence, _ = ip.derive_products(
        [{"url": "https://www.usaa.com/", "raw_content": link}], "usaa.com"
    )
    assert evidence[0]["quote"] == "[Renters](https://www.usaa.com/insurance/property/renters/)"
