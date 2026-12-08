"""Cycle/resume logic and run_job end to end with a fake API (no network, fake time)."""

import argparse
import json
import re
from datetime import datetime, timedelta, timezone

import pytest

from scraper import config, cycle, fetch_funds, run, storage
from scraper.fetch_portfolio import PORTFOLIO_FILE  # noqa: F401  (patched via run.FILES)
from tests.fakes import FakeResponse, make_client

NOW = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)
FUNDS = ["F1", "F2", "F3", "F4", "F5"]


# ------------------------------------------------------------------ cycle
def test_plan_starts_new_cycle():
    todo, state = cycle.plan(["F2", "F1"], None, NOW, 12)
    assert todo == ["F1", "F2"]
    assert state["done"] == 0 and state["total"] == 2 and state["next_fund_id"] is None


def test_plan_continues_from_next_fund():
    todo, state = cycle.plan(FUNDS, {"next_fund_id": "F3", "done": 2, "cycle_started_at": "x"}, NOW, 12)
    assert todo == ["F3", "F4", "F5"]
    assert state["total"] == 5 and state["cycle_started_at"] == "x"


def test_plan_skips_when_completed_recently_and_restarts_later():
    done = {"next_fund_id": None, "completed_at": (NOW - timedelta(hours=2)).isoformat()}
    assert cycle.plan(FUNDS, done, NOW, 12)[0] == []
    old = {"next_fund_id": None, "completed_at": (NOW - timedelta(hours=20)).isoformat()}
    assert cycle.plan(FUNDS, old, NOW, 12)[0] == FUNDS


def test_advance_records_stop_point_or_completion():
    s = cycle.advance({"done": 2}, 1, ["F4", "F5"], "rate_limited", NOW)
    assert s["next_fund_id"] == "F4" and s["done"] == 3 and s["last_stop_reason"] == "rate_limited"
    s = cycle.advance(s, 2, [], None, NOW)
    assert s["next_fund_id"] is None and s["done"] == 5 and s["completed_at"] == NOW.isoformat()


# --------------------------------------------------------------- run_job
@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    raw, nav, meta = tmp_path / "raw", tmp_path / "nav", tmp_path / "meta"
    for d in (raw, nav, meta):
        d.mkdir()
    files = {
        "fund_list": raw / "fund_list.jsonl", "overview": raw / "overview.jsonl",
        "performance": raw / "performance.jsonl", "fee": raw / "fees.jsonl", "portfolio": raw / "portfolio.jsonl",
    }
    storage.write_jsonl(files["fund_list"], [{"fund_id": f} for f in FUNDS])
    storage.write_jsonl(files["overview"], [{"fund_id": f, "sec_is_active": True} for f in FUNDS])
    for mod in (run, fetch_funds):
        monkeypatch.setattr(mod, "FUND_LIST_FILE", files["fund_list"])
        monkeypatch.setattr(mod, "OVERVIEW_FILE", files["overview"])
        monkeypatch.setattr(mod, "PERFORMANCE_FILE", files["performance"])
    monkeypatch.setattr(run, "FILES", {k: files[k] for k in ("overview", "fee", "portfolio", "performance")})
    monkeypatch.setattr(config, "NAV_DIR", nav)
    monkeypatch.setattr(config, "LAST_RUN_FILE", meta / "last_run.json")
    monkeypatch.setattr(config, "STOP_RESERVE_SEC", 0)
    monkeypatch.setattr(run, "_now", lambda: NOW)
    return files | {"nav": nav, "last_run": meta / "last_run.json"}


def api_router(rate_limited: set[str] = frozenset()):
    def route(url, params):
        fid = re.search(r"/funds/([^/]+)", url).group(1)
        if fid in rate_limited:
            return FakeResponse(429, {"status": False}, {"Retry-After": "1"})
        if url.endswith("/performance"):
            return FakeResponse(200, {"status": True, "data": {"fund_id": fid, "data_date": "2026-12-04T00:00:00Z"}})
        if "/nav/q" in url:
            navs = [{"date": "2026-12-04T00:00:00Z", "value": 10.0, "amount": 100.0}]
            return FakeResponse(200, {"status": True, "data": {"navs": navs}})
        return FakeResponse(200, {"status": True, "data": {"fund_id": fid, "sec_is_active": True}})
    return route


def args(**kw):
    return argparse.Namespace(limit=kw.get("limit", 0), funds=kw.get("funds", ""))


def run_once(job, client, a=None):
    last = storage.read_json(config.LAST_RUN_FILE, default={}) or {}
    report, state, code = run.run_job(job, client, a or args(), last)
    out = run.write_last_run(last, job, report, state)
    return out, code


def test_daily_rate_limited_run_resumes_from_the_stuck_fund(data_dir):
    client, _, _ = make_client(router=api_router(rate_limited={"F3"}))
    out, code = run_once("daily", client)
    job = out["jobs"]["daily"]
    assert code == run.EXIT_RATE_LIMITED
    assert job["stopped_reason"] == "rate_limited" and job["funds_processed"] == 2
    assert job["stats"]["http_429"] == 3 and job["stats"]["requests"] == 2 * 2 + 3
    assert out["resume"]["daily"]["next_fund_id"] == "F3" and out["resume"]["daily"]["done"] == 2
    # work done before the stop is saved
    assert {r["fund_id"] for r in storage.read_jsonl(data_dir["performance"])} == {"F1", "F2"}
    assert sorted(p.stem for p in data_dir["nav"].glob("*.csv")) == ["F1", "F2"]

    # next run: API is fine again, continues at F3 and completes the cycle
    client2, session2, _ = make_client(router=api_router())
    out, code = run_once("daily", client2)
    assert code == run.EXIT_OK
    assert session2.calls[0][0].endswith("/funds/F3/performance")
    assert out["jobs"]["daily"]["funds_processed"] == 3
    assert out["resume"]["daily"]["next_fund_id"] is None
    assert out["resume"]["daily"]["done"] == 5 and out["resume"]["daily"]["completed_at"] == NOW.isoformat()


def test_daily_time_budget_stop_then_skip_after_completion(data_dir):
    # each fund = 2 requests with 1.5-4 s gaps; 12 s of budget fits only part of the funds
    client, _, _ = make_client(router=api_router(), deadline=12)
    out, code = run_once("daily", client)
    job, state = out["jobs"]["daily"], out["resume"]["daily"]
    assert code == run.EXIT_OK
    assert job["stopped_reason"] == "time_budget"
    assert 0 < job["funds_processed"] < 5
    assert state["next_fund_id"] == FUNDS[job["funds_processed"]]

    client2, _, _ = make_client(router=api_router())
    out, _ = run_once("daily", client2)
    assert out["resume"]["daily"]["next_fund_id"] is None

    # completed a moment ago -> the next run does nothing (no requests)
    client3, session3, _ = make_client(router=api_router())
    out, code = run_once("daily", client3)
    assert code == run.EXIT_OK and session3.calls == []
    assert out["jobs"]["daily"]["funds_planned"] == 0


def test_test_mode_does_not_touch_resume_state(data_dir):
    storage.write_json(data_dir["last_run"], {"resume": {"daily": {"next_fund_id": "F4", "done": 3}}})
    client, _, _ = make_client(router=api_router())
    out, _ = run_once("daily", client, args(limit=2))
    assert out["resume"]["daily"] == {"next_fund_id": "F4", "done": 3}
    assert out["jobs"]["daily"]["mode"] == "test"


def test_weekly_stops_before_loop_when_fund_list_is_rate_limited(data_dir):
    client, _, _ = make_client([FakeResponse(429, {"status": False}, {"Retry-After": "1"})] * 3,
                               router=api_router())
    out, code = run_once("weekly", client)
    assert code == run.EXIT_RATE_LIMITED
    assert out["jobs"]["weekly"]["funds_processed"] == 0
    assert "weekly" not in out["resume"]  # nothing started, nothing to resume


def test_weekly_skips_fee_and_portfolio_for_closed_funds(data_dir):
    def route(url, params):
        if url.endswith("/public/list/"):
            return FakeResponse(200, [{"id": "F1"}, {"id": "F2"}])
        fid = re.search(r"/funds/([^/]+)", url).group(1)
        return FakeResponse(200, {"status": True, "data": {"fund_id": fid, "sec_is_active": fid != "F2"}})
    client, session, _ = make_client(router=route)
    out, code = run_once("weekly", client)
    urls = [u for u, _ in session.calls]
    assert code == run.EXIT_OK
    assert sum("/funds/F1" in u for u in urls) == 3 and sum("/funds/F2" in u for u in urls) == 1
    assert out["jobs"]["weekly"]["stats"]["requests"] == 5
    assert json.loads(data_dir["last_run"].read_text())["resume"]["weekly"]["completed_at"] == NOW.isoformat()
