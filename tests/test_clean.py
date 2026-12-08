import math

import pandas as pd
import pytest

from scraper import clean


# --------------------------------------------------------------- primitives
@pytest.mark.parametrize("v", [None, float("nan"), "", " - ", "N/A", "null", pd.NA])
def test_is_missing(v):
    assert clean.is_missing(v)


@pytest.mark.parametrize(
    "v, expected",
    [("1,234.5", 1234.5), ("1.5%", 1.5), (2, 2.0), ("-0.3", -0.3), ("-", None), ("abc", None),
     (float("nan"), None), (float("inf"), None), (True, None)],
)
def test_to_float(v, expected):
    assert clean.to_float(v) == expected


@pytest.mark.parametrize("v, expected", [(0, None), (-5, None), ("0", None), (None, None), (1e9, 1e9), ("100", 100.0)])
def test_clean_net_assets_zero_is_missing(v, expected):
    assert clean.clean_net_assets(v) == expected


def test_to_date_and_bool():
    assert clean.to_date("2025-08-22T00:00:00Z") == "2025-08-22"
    assert clean.to_date("-") is None
    assert clean.to_bool("False") is False
    assert clean.to_bool(True) is True
    assert clean.to_bool(None) is None


# --------------------------------------------------------- portfolio JSON
def test_parse_elements_accepts_list_json_and_python_repr():
    as_list = [{"name": "หุ้น", "percent": 90}]
    assert clean.parse_elements(as_list) == as_list
    assert clean.parse_elements('[{"name": "หุ้น", "percent": 90}]') == as_list
    assert clean.parse_elements("[{'name': 'หุ้น', 'percent': 90}]") == as_list
    assert clean.parse_elements({"elements": as_list}) == as_list
    assert clean.parse_elements("not json") == []
    assert clean.parse_elements(float("nan")) == []


def test_explode_portfolio_keeps_order_and_skips_bad_rows():
    records = [{
        "fund_id": "F1",
        "asset_allocation": {
            "data_date": "2025-06-01T00:00:00Z",
            "elements": [{"name": "หุ้น", "percent": 80}, {"name": "", "percent": 5}, {"name": "เงินฝาก", "percent": "20"}],
        },
    }, {"fund_id": "F2", "asset_allocation": None}]
    df = clean.explode_portfolio(records, "asset_allocation")
    assert df["name"].tolist() == ["หุ้น", "เงินฝาก"]
    assert df["percent"].tolist() == [80, 20]
    assert df["data_date"].unique().tolist() == ["2025-06-01"]
    assert df["rank"].tolist() == [1, 3]


def test_split_region_market_each_sums_to_100():
    records = [{
        "fund_id": "F1",
        "regional_exposure": {"elements": [
            {"name": "Asia - Emerging", "percent": 70},
            {"name": "United States", "percent": 30},
            {"name": "Emerging Market", "percent": 70},
            {"name": "Developed Country", "percent": 30},
        ]},
    }]
    df = clean.explode_portfolio(records, "regional_exposure")
    assert df["percent"].sum() == 200  # ข้อมูลดิบรวมกันเป็น 200%
    regions, markets = clean.split_region_market(df)
    assert regions["percent"].sum() == 100
    assert markets["percent"].sum() == 100
    assert set(markets["name"]) == {"Emerging Market", "Developed Country"}


def test_portfolio_tables_has_region_and_market():
    tables = clean.portfolio_tables([])
    assert set(tables) == {"top_holdings", "asset_allocation", "global_stock_sector", "region", "market"}
    assert all(t.empty for t in tables.values())


def test_legacy_csv_to_records_rebuilds_nested_sections():
    df = pd.DataFrame([{
        "status": True,
        "data.fund_id": "F1",
        "data.asset_allocation.data_date": "2025-06-01T00:00:00Z",
        "data.asset_allocation.elements": "[{'name': 'หุ้น', 'percent': 99.5}]",
        "data.asset_allocation": float("nan"),
        "data.returns_year": "[{'year': 2024, 'value': 1.5}]",
    }])
    rec = clean.legacy_csv_to_records(df)[0]
    assert rec["fund_id"] == "F1"
    assert rec["asset_allocation"]["elements"] == [{"name": "หุ้น", "percent": 99.5}]
    assert rec["returns_year"] == [{"year": 2024, "value": 1.5}]
    assert "status" not in rec


# --------------------------------------------------------------------- fees
def test_parse_fees_uses_actual_value_and_skips_baht_units():
    rec = {"fees": [
        {"description": "ค่าธรรมเนียมการขายหน่วยลงทุน (Front-end Fee)", "rate": "1.5", "actual_value": "1", "unit": "%"},
        {"description": "ค่าธรรมเนียมการจัดการ", "rate": "1.61", "actual_value": "-", "unit": "% ต่อปี"},
        {"description": "ค่าธรรมเนียมการโอนหน่วยลงทุน", "rate": "100", "actual_value": "100", "unit": "บาท"},
        {"description": "ค่าธรรมเนียมและค่าใช้จ่ายรวมทั้งหมด", "rate": "2.38", "actual_value": "1.75", "unit": "% ต่อปี"},
    ]}
    fees = clean.parse_fees(rec)
    assert fees["front_end"] == 1
    assert fees["management"] == 1.61  # actual ว่าง ใช้ rate แทน
    assert fees["total_expense"] == 1.75
    assert fees["back_end"] is None


# ------------------------------------------------------------- fund table
def _overview(fid, active=True, **kw):
    return {"fund_id": fid, "short_code": fid, "sec_is_active": active, "real_management_fee": 1.0, **kw}


def test_build_fund_table_filters_inactive_and_merges():
    overview = [_overview("A"), _overview("B", active=False), _overview("C", active=None), _overview("D", active="False")]
    performance = [
        {"fund_id": "A", "net_assets": 0, "total_return_1y": "5.5", "data_date": "2025-08-22T00:00:00Z"},
        {"fund_id": "C", "net_assets": 1e9, "total_return_1y": None},
    ]
    df = clean.build_fund_table(overview, performance)
    assert df.index.tolist() == ["A", "C"]  # B และ D ปิดแล้ว, C ค่าว่างถือว่ายังเปิด
    assert df.at["A", "net_assets"] is None or math.isnan(df.at["A", "net_assets"])
    assert df.at["A", "return_1y"] == 5.5
    assert df.at["A", "nav_date"] == "2025-08-22"
    assert df.at["C", "net_assets"] == 1e9
    assert df.at["A", "fee_management"] == 1.0  # fallback จาก overview


def test_build_fund_table_tax_type_fallback():
    df = clean.build_fund_table([_overview("A", tax_saving_fund="RMF - Equity"), _overview("B", fund_tax_type="SSF")])
    assert df.at["A", "tax_type"] == "RMF"
    assert df.at["B", "tax_type"] == "SSF"


def test_build_fund_table_keeps_inactive_when_asked():
    df = clean.build_fund_table([_overview("A"), _overview("B", active=False)], active_only=False)
    assert len(df) == 2


def test_returns_by_year_sorted_and_cleaned():
    perf = {"returns_year": [{"year": 2024, "value": 2}, {"year": 2023, "value": None}, {"year": 2022, "value": "-1.5"}]}
    assert clean.returns_by_year(perf) == [{"year": 2022, "value": -1.5}, {"year": 2024, "value": 2.0}]
