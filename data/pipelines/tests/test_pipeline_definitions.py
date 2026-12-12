"""Dagster code location: assets, RUNNING schedules, retry policy and run metadata (no network)."""

import pytest
from dagster import DefaultScheduleStatus, Failure, build_asset_context
from zeus_pipelines import definitions as d


def test_definitions_load_with_running_schedules():
    defs = d.defs
    keys = {a.key.to_user_string() for a in defs.resolve_all_asset_specs()}
    assert keys == {
        "warehouse_connectivity",
        "live_conditions_fast",
        "live_conditions_slow",
        "insurance_averages",
        "insurance_providers",
    }
    crons = {}
    for name in (
        "live_conditions_fast_schedule",
        "live_conditions_slow_schedule",
        "insurance_averages_schedule",
        "insurance_providers_schedule",
    ):
        s = defs.resolve_schedule_def(name)
        assert s.default_status == DefaultScheduleStatus.RUNNING
        assert s.execution_timezone == "America/Chicago"
        crons[name] = s.cron_schedule
    assert crons["live_conditions_fast_schedule"] == "*/30 * * * *"
    assert crons["live_conditions_slow_schedule"].endswith("* * *")  # daily
    assert crons["insurance_averages_schedule"].split()[2:] == ["2", "*", "*"]  # monthly


def test_refresher_assets_have_retry_policy():
    for a in (
        d.live_conditions_fast,
        d.live_conditions_slow,
        d.insurance_averages,
        d.insurance_providers,
    ):
        policy = a.op.retry_policy
        assert policy is not None and policy.max_retries >= 1


def test_topic_split_covers_every_topic():
    from zeus_pipelines.live_conditions import TOPICS

    assert set(d.FAST_TOPICS) | set(d.SLOW_TOPICS) == set(TOPICS)
    assert not set(d.FAST_TOPICS) & set(d.SLOW_TOPICS)


@pytest.fixture
def fake_db(monkeypatch):
    class _NoDb:
        def connect(self):
            raise RuntimeError("no database in unit tests")

    monkeypatch.setattr(d, "pipelines_engine", lambda: _NoDb())


def test_fast_asset_calls_refresh_and_reports_statuses(monkeypatch, fake_db):
    seen = {}

    def fake_refresh(engine, api_key, topic_keys, log=None):
        seen["topics"], seen["key"] = list(topic_keys), api_key
        return {t: "ok (low)" for t in topic_keys}

    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    monkeypatch.setattr(d.lc, "refresh", fake_refresh)
    result = d.live_conditions_fast(build_asset_context())
    assert seen == {"topics": list(d.FAST_TOPICS), "key": "tvly-test"}
    md = result.metadata
    assert md["ok"] == len(d.FAST_TOPICS) and md["errors"] == 0
    assert md["rows_in_table_for_topics"] == -1  # count unavailable → metadata only


def test_tavily_topics_skipped_without_key(monkeypatch, fake_db):
    seen = {}

    def fake_refresh(engine, api_key, topic_keys, log=None):
        seen["topics"] = list(topic_keys)
        return {t: "ok (low)" for t in topic_keys}

    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.setattr(d.lc, "refresh", fake_refresh)
    result = d.live_conditions_fast(build_asset_context())
    assert "utility_outages" not in seen["topics"]
    assert result.metadata["statuses"]["utility_outages"].startswith("skipped")


def test_all_errors_fail_the_run_so_it_is_retried():
    with pytest.raises(Failure) as exc:
        d._result({"a": "error: ConnectTimeout", "b": "error: HTTPStatusError"})
    assert exc.value.allow_retries is not False
    ok = d._result({"a": "ok (1 rows)", "b": "error: X"})
    assert ok.metadata["ok"] == 1 and ok.metadata["errors"] == 1


def test_insurance_assets_need_tavily_key_and_do_not_retry(monkeypatch, fake_db):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    with pytest.raises(Failure) as exc:
        d.insurance_averages(build_asset_context())
    assert exc.value.allow_retries is False


def test_insurance_assets_call_refresh(monkeypatch, fake_db):
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    monkeypatch.setattr(d.ins_avg, "refresh", lambda engine, key: {"naic": "ok"})
    monkeypatch.setattr(
        d.ins_prov, "refresh", lambda engine, key, log=None: {"homeowners": "ok (10 providers)"}
    )
    assert d.insurance_averages(build_asset_context()).metadata["ok"] == 1
    assert d.insurance_providers(build_asset_context()).metadata["ok"] == 1
