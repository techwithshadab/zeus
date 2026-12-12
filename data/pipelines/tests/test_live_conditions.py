from datetime import UTC, datetime

from zeus_pipelines.live_conditions import TOPICS, build_nws_row, build_row, nws_level, trust_for

NOW = datetime(2026, 12, 12, tzinfo=UTC)


def test_tavily_topics_never_get_a_parsed_level():
    # Regression: a real run read an unrelated "72%" as a radon rate. Levels must stay unknown.
    payload = {
        "answer": "Cook County has low average indoor radon; 72% of something else was above 4 pCi/L.",
        "results": [
            {"url": "https://www.epa.gov/radon/x", "title": "EPA radon", "content": "AQI 8"}
        ],
    }
    row = build_row(TOPICS["radon"], payload, NOW)
    assert row.level == "unknown" and row.metric_value is None
    assert row.summary.startswith("Cook County has low average")


def test_build_row_enforces_domain_allowlist_and_ttl():
    payload = {
        "results": [
            {"url": "https://random-blog.example/radon", "title": "Blog"},
            {"url": "https://iema.illinois.gov/radon/data", "title": "IEMA radon data"},
        ]
    }
    row = build_row(TOPICS["radon"], payload, NOW)
    assert [s["url"] for s in row.sources] == ["https://iema.illinois.gov/radon/data"]
    assert row.sources[0]["trust_level"] == "official" and row.expires_at > NOW


def test_no_allowed_sources_yields_nothing():
    assert build_row(TOPICS["air_quality"], {"results": [{"url": "https://x.example/a"}]}) is None


def test_nws_levels():
    assert nws_level([]) == "low"
    assert nws_level(["Wind Chill Advisory"]) == "moderate"
    assert nws_level(["Winter Storm Warning"]) == "high"


def test_nws_rows_filter_by_topic_and_cite_alerts():
    payload = {
        "features": [
            {
                "properties": {
                    "event": "Extreme Cold Warning",
                    "headline": "Extreme Cold Warning until 9 AM",
                    "@id": "https://api.weather.gov/alerts/abc",
                    "sent": "2026-12-12T03:00:00Z",
                }
            },
            {
                "properties": {
                    "event": "Flood Watch",
                    "headline": "Flood Watch",
                    "@id": "https://api.weather.gov/alerts/def",
                }
            },
        ]
    }
    cold = build_nws_row(TOPICS["extreme_temperature"], payload, NOW)
    assert cold.level == "high" and cold.sources[0]["url"].endswith("/abc")
    flood = build_nws_row(TOPICS["flooding"], payload, NOW)
    assert flood.level == "moderate"
    quiet = build_nws_row(TOPICS["weather_alerts"], {"features": []}, NOW)
    assert quiet.level == "low" and "No active" in quiet.summary


def test_trust_levels():
    assert trust_for("https://www.weather.gov/lot/") == "official"
    assert trust_for("https://www.chicagotribune.com/x") == "news"
    assert trust_for("https://www.comed.com/outages") == "vetted"
