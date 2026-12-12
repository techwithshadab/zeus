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


from zeus_pipelines.live_conditions import build_aqi_row, build_radon_rows  # noqa: E402

AIRNOW_SAMPLE = "\n".join(
    [
        "12/12/26|12/12/26|14:00|CST|0|O|Y|Chicago|IL|41.8410|-87.6745|PM2.5|39|Good|No||Illinois EPA",
        "12/12/26|12/12/26|14:00|CST|0|O|N|Chicago|IL|41.8410|-87.6745|OZONE|20|Good|No||Illinois EPA",
        "12/10/26|12/13/26||CST|1|F|Y|Chicago|IL|41.8410|-87.6745|PM2.5||Moderate|No||Illinois EPA",
        "12/12/26|12/12/26|14:00|CST|0|O|Y|Peoria|IL|40.7|-89.6|PM2.5|160|Unhealthy|No||Illinois EPA",
    ]
)


def test_aqi_uses_chicago_observed_primary_pollutant():
    row = build_aqi_row(AIRNOW_SAMPLE, NOW)
    assert (row.level, row.metric_value, row.metric_name) == ("low", 39.0, "AQI (PM2.5)")
    assert "Good (AQI 39, PM2.5)" in row.summary and "Tomorrow's forecast: Moderate" in row.summary


def test_aqi_missing_chicago_returns_none():
    assert build_aqi_row("x|y", NOW) is None


def test_radon_rows_exact_shares_with_small_zip_suppression():
    totals = {
        60641: {"n": 377, "mean": 2.6},
        60657: {"n": 660, "mean": 0.8},
        60601: {"n": 11, "mean": 0.8},
    }
    high = {60641: {"n": 61}, 60657: {"n": 2}}
    rows = {(r.scope, r.scope_key): r for r in build_radon_rows(totals, high, NOW)}
    assert ("zip", "60601") not in rows  # < 20 tests → suppressed
    r = rows[("zip", "60641")]
    assert r.metric_value == 16.2 and r.metric_unit == "percent"
    assert r.level == "unknown"  # never a reassuring badge for radon
    assert "only way to know" in r.summary and r.sources[0]["trust_level"] == "official"
    city = rows[("citywide", "chicago")]
    assert city.metric_value == round(100 * 63 / 1048, 1)  # includes the suppressed ZIP's tests
