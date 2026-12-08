"""Politeness of the Finnomena client: delays, long pauses, backoff, Retry-After, 429 handling.

Time and HTTP are faked (tests/fakes.py), so nothing sleeps and nothing touches the network.
"""

from datetime import timedelta
from email.utils import format_datetime

import pytest

from scraper import config
from scraper.client import (
    BudgetExceeded, FetchError, FinnomenaClient, PoliteSettings, RateLimitedError, parse_retry_after,
)
from tests.fakes import NOW, OK, TIMEOUT, FakeResponse, make_client


def r429(retry_after=None):
    return FakeResponse(429, {"status": False}, {"Retry-After": retry_after} if retry_after is not None else {})


# ----------------------------------------------------------------- delays
def test_no_delay_before_first_request_and_random_gap_after():
    client, session, ft = make_client([OK] * 6)
    for _ in range(6):
        client.get_json("x")
    assert len(session.calls) == 6
    assert len(ft.sleeps) == 5  # one gap between each pair, none before the first
    assert all(1.5 <= s <= 4.0 for s in ft.sleeps)
    assert len(set(round(s, 6) for s in ft.sleeps)) > 1  # actually random


def test_delay_range_comes_from_settings():
    client, _, ft = make_client([OK] * 20, min_delay=2.0, max_delay=2.5)
    for _ in range(20):
        client.get_json("x")
    assert all(2.0 <= s <= 2.5 for s in ft.sleeps)


def test_time_already_spent_counts_toward_the_gap():
    client, _, ft = make_client([OK] * 2)
    client.get_json("x")
    ft.advance(10)  # e.g. parsing and writing files took longer than max_delay
    client.get_json("x")
    assert ft.sleeps == []


def test_long_pause_after_every_50_requests():
    client, _, ft = make_client([OK] * 101)
    for _ in range(101):
        client.get_json("x")
    long_pauses = [s for s in ft.sleeps if s >= 30]
    assert len(long_pauses) == 2  # before request 51 and 101
    assert all(30 <= s <= 90 for s in long_pauses)
    assert client.stats.long_pauses == 2
    assert client.stats.requests == 101
    short = [s for s in ft.sleeps if s < 30]
    assert len(short) == 98 and all(1.5 <= s <= 4.0 for s in short)


def test_requests_are_sequential_on_one_session():
    client, session, _ = make_client([OK] * 3)
    for _ in range(3):
        client.get_json("x")
    assert client.session is session
    assert not hasattr(client, "workers")


def test_honest_user_agent():
    client, session, _ = make_client([OK])
    ua = session.headers["User-Agent"]
    assert ua == config.USER_AGENT
    assert "fund-dashboard" in ua and "github.com" in ua
    assert "Mozilla" not in ua and "Chrome" not in ua and "Safari" not in ua


# ----------------------------------------------------------------- backoff
def test_backoff_is_exponential_with_jitter_and_capped():
    client, _, _ = make_client(backoff_cap=40)
    t = client.throttle
    for attempt, exp in enumerate([5, 10, 20, 40, 40]):
        values = [t.backoff(attempt, 5) for _ in range(200)]
        assert all(exp / 2 <= v <= exp for v in values)
        assert max(values) - min(values) > exp / 4  # jitter actually spreads the waits


def test_5xx_and_timeouts_are_retried_with_growing_backoff():
    client, session, ft = make_client([FakeResponse(503), TIMEOUT, FakeResponse(502), OK])
    assert client.get_json("x") == {"x": 1}
    assert len(session.calls) == 4
    # time between attempts = max(backoff, normal 1.5-4 s gap); backoff: base 5 * 2**attempt, equal jitter
    gaps = [b - a for a, b in zip(session.call_times, session.call_times[1:])]
    assert 2.5 <= gaps[0] <= 5
    assert 5 <= gaps[1] <= 10
    assert 10 <= gaps[2] <= 20
    assert client.stats.http_5xx == 2 and client.stats.network_errors == 1 and client.stats.retries == 3


def test_gives_up_after_five_retries():
    client, session, _ = make_client([FakeResponse(500)] * 10)
    with pytest.raises(FetchError, match="5 retries"):
        client.get_json("x")
    assert len(session.calls) == 6  # first try + 5 retries


def test_4xx_is_not_retried():
    client, session, _ = make_client([FakeResponse(404, {"status": False})])
    with pytest.raises(FetchError, match="404"):
        client.get_json("x")
    assert len(session.calls) == 1


def test_status_false_raises_fetch_error():
    client, _, _ = make_client([FakeResponse(200, {"status": False, "error_message": "ไม่พบข้อมูล"})])
    with pytest.raises(FetchError, match="ไม่พบข้อมูล"):
        client.get_json("x")


# -------------------------------------------------------------- Retry-After
def test_retry_after_seconds_is_honoured():
    client, _, ft = make_client([r429("7"), OK])
    assert client.get_json("x") == {"x": 1}
    assert ft.sleeps == [7.0]  # waited exactly Retry-After; the normal gap was already covered


def test_retry_after_http_date_is_honoured():
    when = format_datetime(NOW + timedelta(seconds=120), usegmt=True)
    client, _, ft = make_client([r429(when), OK])
    client.get_json("x")
    assert ft.sleeps == [120.0]


def test_retry_after_on_503_is_honoured():
    client, _, ft = make_client([FakeResponse(503, headers={"Retry-After": "12"}), OK])
    client.get_json("x")
    assert ft.sleeps == [12.0]


def test_429_without_retry_after_uses_slower_backoff():
    client, _, ft = make_client([r429(), OK])
    client.get_json("x")
    assert 15 <= ft.sleeps[0] <= 30  # backoff_base_429 = 30 -> [15, 30]


@pytest.mark.parametrize(
    "value, expected",
    [("10", 10.0), (" 3 ", 3.0), ("-5", 0.0), ("", None), (None, None), ("soon", None),
     (format_datetime(NOW + timedelta(minutes=2), usegmt=True), 120.0),
     (format_datetime(NOW - timedelta(minutes=2), usegmt=True), 0.0)],
)
def test_parse_retry_after(value, expected):
    assert parse_retry_after(value, NOW) == expected


# ---------------------------------------------------------- stop the run
def test_repeated_429_stops_the_run():
    client, session, _ = make_client([r429("1")] * 10)
    with pytest.raises(RateLimitedError):
        client.get_json("x")
    assert len(session.calls) == 3  # max_consecutive_429 = 3
    assert client.stats.http_429 == 3


def test_429_counter_resets_after_a_success():
    client, _, _ = make_client([r429("1"), r429("1"), OK, r429("1"), r429("1"), OK])
    assert client.get_json("a") == {"x": 1}
    assert client.get_json("b") == {"x": 1}
    assert client.stats.http_429 == 4


def test_too_long_retry_after_stops_instead_of_waiting():
    client, _, ft = make_client([r429("3600"), OK])
    with pytest.raises(RateLimitedError, match="Retry-After"):
        client.get_json("x")
    assert ft.sleeps == []


def test_budget_exceeded_when_a_wait_would_pass_the_deadline():
    client, _, _ = make_client([OK, OK], deadline=1.0, min_delay=2, max_delay=3)
    client.get_json("x")
    with pytest.raises(BudgetExceeded):
        client.get_json("x")


def test_budget_exceeded_on_backoff():
    client, _, _ = make_client([FakeResponse(500), OK], deadline=1.0)
    with pytest.raises(BudgetExceeded):
        client.get_json("x")


# --------------------------------------------------------------- settings
def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("FINNOMENA_MIN_DELAY", "6")
    monkeypatch.setenv("FINNOMENA_MAX_DELAY", "2")  # swapped on purpose
    monkeypatch.setenv("FINNOMENA_BATCH_SIZE", "0")
    monkeypatch.setenv("FINNOMENA_MAX_RETRIES", "not a number")
    s = PoliteSettings.from_env()
    assert (s.min_delay, s.max_delay) == (2, 6)
    assert s.batch_size == 1
    assert s.max_retries == 5


def test_defaults_match_the_politeness_policy():
    s = PoliteSettings()
    assert (s.min_delay, s.max_delay) == (1.5, 4.0)
    assert (s.batch_size, s.batch_pause_min, s.batch_pause_max) == (50, 30, 90)
    assert s.max_retries == 5


def test_default_client_builds_one_session():
    c = FinnomenaClient()
    assert c.session.headers["User-Agent"] == config.USER_AGENT
