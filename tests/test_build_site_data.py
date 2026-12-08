"""build_site_data: small fixture data in tmp_path -> JSON for the web app."""

import json
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from scraper import build_site_data as bsd
from scraper import config, storage

PERF_BASE = {"data_date": "2026-12-04T00:00:00Z", "total_return_1y": 5.5, "total_return_3y": 2.0,
             "total_return_5y": None, "std_1y": 12.3, "net_assets": 1_000_000_000,
             "returns_year": [{"year": 2024, "value": 10.0}, {"year": 2025, "value": -2.0}]}


def nav_frame(n=300, start=10.0, seed=0):
    rng = np.random.default_rng(seed)
    days = [date(2025, 1, 1) + timedelta(days=i) for i in range(n)]
    values = start + np.cumsum(rng.normal(0, 0.05, n))
    return pd.DataFrame({"date": [d.isoformat() for d in days], "value": values.round(4), "amount": 1e6})


@pytest.fixture
def site(tmp_path, monkeypatch):
    raw, nav, out = tmp_path / "raw", tmp_path / "nav", tmp_path / "site"
    raw.mkdir(), nav.mkdir()
    overview = [
        {"fund_id": "A", "short_code": "AAA", "name_th": "กองเอ", "amc_name_en": "AMC1", "sec_is_active": True,
         "aimc_category_id": "C1", "aimc_category_name_th": "หุ้นไทย", "aimc_broad_category_name_th": "ตราสารทุน",
         "risk_level": 6, "real_management_fee": 1.5, "net_expense_ratio": 1.8},
        {"fund_id": "B", "short_code": "BBB", "name_th": "กองบี", "amc_name_en": "AMC2", "sec_is_active": True,
         "aimc_category_id": "C1", "aimc_category_name_th": "หุ้นไทย", "aimc_broad_category_name_th": "ตราสารทุน",
         "risk_level": 6, "fund_tax_type": "RMF"},
        {"fund_id": "Z", "short_code": "ZZZ", "name_th": "กองปิด", "sec_is_active": False},
    ]
    performance = [
        {"fund_id": "A", **PERF_BASE},
        {"fund_id": "B", **PERF_BASE, "net_assets": 0, "total_return_1y": None,
         "returns_year": [{"year": 2024, "value": 20.0}]},
    ]
    portfolio = [{"fund_id": "A", "regional_exposure": {"data_date": "2026-11-30T00:00:00Z", "elements": [
        {"name": "Asia - Emerging", "percent": 100}, {"name": "Emerging Market", "percent": 100}]}}]
    storage.write_jsonl(raw / "overview.jsonl", overview)
    storage.write_jsonl(raw / "performance.jsonl", performance)
    storage.write_jsonl(raw / "portfolio.jsonl", portfolio)
    storage.write_nav(nav / "A.csv", nav_frame())
    last_run = tmp_path / "last_run.json"
    last_run.write_text(json.dumps({"updated_at": "2026-12-08T15:00:00+00:00", "data_date": "2026-12-04"}))

    monkeypatch.setattr(bsd, "OVERVIEW_FILE", raw / "overview.jsonl")
    monkeypatch.setattr(bsd, "PERFORMANCE_FILE", raw / "performance.jsonl")
    monkeypatch.setattr(bsd, "FEES_FILE", raw / "fees.jsonl")
    monkeypatch.setattr(bsd, "PORTFOLIO_FILE", raw / "portfolio.jsonl")
    monkeypatch.setattr(config, "NAV_DIR", nav)
    monkeypatch.setattr(config, "LAST_RUN_FILE", last_run)
    summary = bsd.build(out_dir=out, indicator_rows=100)
    return out, summary


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def funds_rows(out):
    f = load(out / "funds.json")
    return {r[0]: dict(zip(f["columns"], r)) for r in f["rows"]}


def test_only_active_funds_and_expected_columns(site):
    out, summary = site
    rows = funds_rows(out)
    assert set(rows) == {"A", "B"} and summary["funds"] == 2
    a = rows["A"]
    for col in ("fund_id", "name_th", "amc_name_en", "aimc_category_name_th", "risk_level", "return_1y",
                "return_3y", "return_5y", "std_1y", "fee_management", "fee_total_expense", "net_assets", "has_nav"):
        assert col in a
    assert a["return_1y"] == 5.5 and a["return_5y"] is None and a["risk_level"] == 6
    assert a["has_nav"] is True and rows["B"]["has_nav"] is False


def test_nulls_and_zero_net_assets(site):
    rows = funds_rows(site[0])
    assert rows["B"]["net_assets"] is None  # 0 from the API means unknown
    assert rows["B"]["return_1y"] is None
    assert rows["B"]["tax_type"] == "RMF"


def test_meta_json(site):
    meta = load(site[0] / "meta.json")
    assert meta == {"updated_at": "2026-12-08T15:00:00+00:00", "data_date": "2026-12-04", "fund_count": 2,
                    "funds_with_nav": 1, "source": "Finnomena", "source_url": "https://www.finnomena.com"}
    assert not (site[0] / "last_run.json").exists()


def test_nav_file_decodes_and_aligns_with_indicators(site):
    out, _ = site
    assert sorted(p.name for p in (out / "nav").iterdir()) == ["A.json"]
    nav = load(out / "nav" / "A.json")
    src = nav_frame()
    # decode t0 + dt back to dates
    d = date.fromisoformat(nav["t0"])
    dates = []
    for step in nav["dt"]:
        d += timedelta(days=step)
        dates.append(d.isoformat())
    assert dates == src["date"].tolist()
    assert nav["v"] == pytest.approx(src["value"].tolist())
    assert nav["ind_from"] == len(src) - 100
    for col in ("EMA20", "EMA50", "EMA200", "Bollinger_Upper", "Bollinger_Lower", "MACD", "MACD_Signal",
                "MACD_Histogram", "RSI14", "%K", "%D"):
        assert len(nav["ind"][col]) == 100, col
    assert all(0 <= x <= 100 for x in nav["ind"]["RSI14"] if x is not None)


def test_detail_file_has_no_nav_but_has_portfolio_and_category_average(site):
    out, _ = site
    a = load(out / "funds" / "A.json")
    assert "nav" not in a and a["has_nav"] is True
    assert a["portfolio"]["region"]["items"] == [["Asia - Emerging", 100]]
    assert a["portfolio"]["market"]["items"] == [["Emerging Market", 100]]
    assert a["returns_year"] == [{"year": 2024, "fund": 10, "category_avg": 15},
                                 {"year": 2025, "fund": -2, "category_avg": -2}]
    assert a["performance"]["1y"]["fund"] == 5.5
    assert not (out / "funds" / "Z.json").exists()


def test_build_is_deterministic_and_removes_stale_files(site, tmp_path):
    out, _ = site
    (out / "nav" / "OLD.json").write_text("{}")
    before = {p.relative_to(out): p.read_bytes() for p in out.rglob("*.json") if p.name != "OLD.json"}
    bsd.build(out_dir=out, indicator_rows=100)
    after = {p.relative_to(out): p.read_bytes() for p in out.rglob("*.json")}
    assert after == before


def test_json_has_no_nan(site):
    for p in site[0].rglob("*.json"):
        text = p.read_text(encoding="utf-8")
        assert "NaN" not in text and "Infinity" not in text, p
