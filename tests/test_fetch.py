"""ทดสอบ logic incremental NAV และ client (ไม่ยิง network จริง)"""

from datetime import date

import pandas as pd
import pytest
import requests

from scraper import storage
from scraper.client import FetchError, FinnomenaClient, fetch_all
from scraper.fetch_nav import choose_range, merge_nav, navs_to_frame, update_fund_nav


@pytest.mark.parametrize(
    "last, expected",
    [(None, "MAX"), ("2026-12-07", "1W"), ("2026-11-20", "1M"), ("2026-10-01", "3M"),
     ("2026-03-01", "1Y"), ("2020-01-01", "MAX"), ("garbage", "MAX")],
)
def test_choose_range(last, expected):
    assert choose_range(last, date(2026, 12, 8)) == expected


def _navs(*pairs):
    return [{"date": f"{d}T00:00:00Z", "value": v, "amount": v * 100} for d, v in pairs]


def test_merge_nav_only_adds_missing_dates():
    existing = navs_to_frame(_navs(("2026-12-01", 10.0), ("2026-12-02", 10.1)))
    new = navs_to_frame(_navs(("2026-12-02", 99.0), ("2026-12-03", 10.2)))
    merged, added = merge_nav(existing, new)
    assert added == 1
    assert merged["date"].tolist() == ["2026-12-01", "2026-12-02", "2026-12-03"]
    assert merged.loc[merged["date"] == "2026-12-02", "value"].item() == 10.1  # ไม่ทับของเดิม


class FakeClient:
    def __init__(self, navs):
        self.navs = navs
        self.calls = []

    def fund_nav(self, fund_id, range_):
        self.calls.append(range_)
        return self.navs


def test_update_fund_nav_incremental(tmp_path):
    path = tmp_path / "F1.csv"
    storage.write_nav(path, navs_to_frame(_navs(("2026-12-03", 10.0), ("2026-12-04", 10.1))))
    client = FakeClient(_navs(("2026-12-04", 10.1), ("2026-12-07", 10.3)))

    res = update_fund_nav(client, "F1", date(2026, 12, 8), nav_dir=tmp_path)
    assert client.calls == ["1W"]
    assert res["status"] == "updated" and res["new_rows"] == 1
    assert storage.read_nav(path)["date"].tolist() == ["2026-12-03", "2026-12-04", "2026-12-07"]

    # รอบสองไม่มีข้อมูลใหม่ -> ไฟล์ไม่ถูกเขียน
    res = update_fund_nav(client, "F1", date(2026, 12, 8), nav_dir=tmp_path)
    assert res["status"] == "no_new_data"


def test_update_fund_nav_skips_request_when_up_to_date(tmp_path):
    storage.write_nav(tmp_path / "F1.csv", navs_to_frame(_navs(("2026-12-07", 10.0))))
    client = FakeClient([])
    res = update_fund_nav(client, "F1", date(2026, 12, 8), latest_available="2026-12-07", nav_dir=tmp_path)
    assert res["status"] == "up_to_date"
    assert client.calls == []


def test_update_fund_nav_new_fund_uses_max(tmp_path):
    client = FakeClient(_navs(("2020-01-01", 10.0)))
    update_fund_nav(client, "NEW", date(2026, 12, 8), nav_dir=tmp_path)
    assert client.calls == ["MAX"]


def test_write_nav_is_deterministic(tmp_path):
    df = navs_to_frame(_navs(("2026-12-02", 10.1), ("2026-12-01", 10.0)))
    p = tmp_path / "x.csv"
    assert storage.write_nav(p, df) is True
    assert storage.write_nav(p, df) is False  # เนื้อหาเหมือนเดิม ไม่เขียนซ้ำ
    assert p.read_text().splitlines()[1].startswith("2026-12-01")


def test_merge_records_keeps_old_on_failure():
    old = [{"fund_id": "A", "v": 1}, {"fund_id": "B", "v": 1}, {"fund_id": "GONE", "v": 1}]
    merged = storage.merge_records(old, {"A": {"v": 2}}, keep_ids=["A", "B"])
    by_id = {r["fund_id"]: r["v"] for r in merged}
    assert by_id == {"A": 2, "B": 1}


# ------------------------------------------------------------------ client
class FakeResponse:
    def __init__(self, status, payload=None, headers=None):
        self.status_code = status
        self._payload = payload
        self.headers = headers or {}
        self.text = str(payload)

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.headers = {}
        self.calls = 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def _client(responses):
    session = FakeSession(responses)
    c = FinnomenaClient(min_interval=0, backoff_base=0, rate_limit_wait=0, max_retries=3, session=session)
    return c, session


def test_client_retries_then_succeeds():
    c, s = _client([requests.Timeout("slow"), FakeResponse(503), FakeResponse(200, {"status": True, "data": {"x": 1}})])
    assert c.get_json("anything") == {"x": 1}
    assert s.calls == 3


def test_client_handles_429_then_success():
    c, s = _client([FakeResponse(429, headers={"Retry-After": "0"}), FakeResponse(200, [1, 2])])
    assert c.get_json("list") == [1, 2]


def test_client_does_not_retry_404():
    c, s = _client([FakeResponse(404, {"status": False})])
    with pytest.raises(FetchError, match="404"):
        c.get_json("missing")
    assert s.calls == 1


def test_client_status_false_raises():
    c, _ = _client([FakeResponse(200, {"status": False, "error_message": "ไม่พบข้อมูล"})])
    with pytest.raises(FetchError, match="ไม่พบข้อมูล"):
        c.get_json("x")


def test_client_gives_up_after_max_retries():
    c, s = _client([FakeResponse(500)] * 3)
    with pytest.raises(FetchError, match="3"):
        c.get_json("x")
    assert s.calls == 3


def test_fetch_all_collects_errors_without_stopping():
    def fn(fid):
        if fid == "BAD":
            raise FetchError("boom")
        return fid.lower()

    results, errors = fetch_all(["A", "BAD", "C", "A"], fn, step="test", workers=2)
    assert results == {"A": "a", "C": "c"}
    assert errors == [{"step": "test", "fund_id": "BAD", "error": "FetchError: boom"}]
