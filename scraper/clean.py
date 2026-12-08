"""ทำความสะอาดข้อมูล raw ให้พร้อมใช้

- แตก JSON ในคอลัมน์พอร์ต (top_holdings, asset_allocation, global_stock_sector, regional_exposure)
- แยก regional_exposure เป็น region กับ market (ข้อมูลดิบรวมกันจนได้ 200%)
- กรองกองที่ sec_is_active เป็นเท็จ
- จัดการค่าว่าง ("-", "", "N/A") และ net_assets = 0 (ถือว่าไม่มีข้อมูล)
"""

from __future__ import annotations

import ast
import json
import math
import re
from typing import Any, Iterable

import numpy as np
import pandas as pd

PORTFOLIO_SECTIONS = ("top_holdings", "asset_allocation", "global_stock_sector", "regional_exposure")

# ชื่อใน regional_exposure ที่เป็น "ประเภทตลาด" ไม่ใช่ภูมิภาค
MARKET_NAMES = frozenset({"Emerging Market", "Developed Country", "Developed Market", "Frontier Market"})

NULL_STRINGS = frozenset({"", "-", "--", "n/a", "na", "nan", "none", "null", "ไม่มี"})


# ---------------------------------------------------------------- primitives
def is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, str) and value.strip().lower() in NULL_STRINGS:
        return True
    return False


def to_float(value: Any) -> float | None:
    """แปลงเป็นตัวเลข รองรับ '1,234.5', '1.5%', ค่าว่าง -> None"""
    if is_missing(value) or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, np.integer, np.floating)):
        f = float(value)
        return None if math.isnan(f) or math.isinf(f) else f
    m = re.search(r"-?\d+(?:\.\d+)?", str(value).replace(",", ""))
    return float(m.group()) if m else None


def to_bool(value: Any) -> bool | None:
    if is_missing(value):
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    s = str(value).strip().lower()
    if s in {"true", "1", "yes", "y"}:
        return True
    if s in {"false", "0", "no", "n"}:
        return False
    return None


def clean_str(value: Any) -> str | None:
    if is_missing(value):
        return None
    return str(value).strip()


def to_date(value: Any) -> str | None:
    """'2025-08-22T00:00:00Z' -> '2025-08-22'"""
    s = clean_str(value)
    if not s or not re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return None
    return s[:10]


def clean_net_assets(value: Any) -> float | None:
    """net_assets <= 0 ถือว่าไม่มีข้อมูล (API ส่ง 0 มาเมื่อยังไม่รายงาน)"""
    f = to_float(value)
    return f if f is not None and f > 0 else None


# ----------------------------------------------------------- portfolio JSON
def parse_elements(value: Any) -> list[dict]:
    """รับ list, JSON string หรือ python-repr string (จาก CSV เก่า) คืน list ของ dict"""
    if isinstance(value, list):
        items = value
    elif isinstance(value, dict):
        items = value.get("elements") or []
    elif is_missing(value):
        return []
    elif isinstance(value, str):
        items = None
        for parser in (json.loads, ast.literal_eval):
            try:
                items = parser(value)
                break
            except (ValueError, SyntaxError, TypeError):
                continue
        if isinstance(items, dict):
            items = items.get("elements") or []
        if not isinstance(items, list):
            return []
    else:
        return []
    return [e for e in items if isinstance(e, dict)]


def explode_portfolio(records: Iterable[dict], section: str) -> pd.DataFrame:
    """แตก elements ของ section หนึ่งเป็นตารางยาว: fund_id, name, percent, data_date, rank"""
    rows = []
    for rec in records:
        fid = rec.get("fund_id")
        sec = rec.get(section)
        if not fid or not sec:
            continue
        if isinstance(sec, dict):
            elements, data_date = parse_elements(sec.get("elements")), to_date(sec.get("data_date"))
        else:
            elements, data_date = parse_elements(sec), None
        for rank, el in enumerate(elements, start=1):
            name = clean_str(el.get("name"))
            pct = to_float(el.get("percent"))
            if not name or pct is None:
                continue
            rows.append({"fund_id": fid, "name": name, "percent": pct, "data_date": data_date, "rank": rank})
    return pd.DataFrame(rows, columns=["fund_id", "name", "percent", "data_date", "rank"])


def split_region_market(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """แยกตาราง regional_exposure เป็น (regions, markets) แต่ละส่วนรวมได้ ~100%"""
    is_market = df["name"].isin(MARKET_NAMES)
    return df[~is_market].reset_index(drop=True), df[is_market].reset_index(drop=True)


def portfolio_tables(records: list[dict]) -> dict[str, pd.DataFrame]:
    tables = {s: explode_portfolio(records, s) for s in PORTFOLIO_SECTIONS}
    regions, markets = split_region_market(tables.pop("regional_exposure"))
    tables["region"] = regions
    tables["market"] = markets
    return tables


def legacy_csv_to_records(df: pd.DataFrame) -> list[dict]:
    """แปลง CSV จาก notebook เดิม (คอลัมน์ 'data.xxx.yyy') กลับเป็น record ซ้อนแบบ API"""
    out = []
    for row in df.to_dict(orient="records"):
        rec: dict = {}
        for col, val in row.items():
            if not col.startswith("data."):
                continue
            parts = col[len("data."):].split(".")
            if is_missing(val):
                val = None
            elif isinstance(val, str) and val[:1] in "[{":
                parsed = parse_elements(val) if parts[-1] == "elements" else None
                if parsed is None:
                    try:
                        parsed = ast.literal_eval(val)
                    except (ValueError, SyntaxError):
                        parsed = val
                val = parsed
            elif isinstance(val, (np.integer, np.floating)):
                val = val.item()
            cur = rec
            for p in parts[:-1]:
                nxt = cur.get(p)
                if not isinstance(nxt, dict):
                    nxt = {}
                    cur[p] = nxt
                cur = nxt
            if parts[-1] in cur and isinstance(cur[parts[-1]], dict) and val is None:
                continue  # อย่าเอา None ทับ section ที่แตกไว้แล้ว
            cur[parts[-1]] = val
        if rec.get("fund_id"):
            out.append(rec)
    return out


# --------------------------------------------------------------------- fees
FEE_KEYS = [
    ("total_expense", "ค่าใช้จ่ายรวมทั้งหมด"),
    ("management", "ค่าธรรมเนียมการจัดการ"),
    ("front_end", "Front-end"),
    ("back_end", "Back-end"),
    ("switch_in", "SWITCHING IN"),
    ("switch_out", "SWITCHING OUT"),
]


def parse_fees(record: dict) -> dict[str, float | None]:
    """ดึงค่าธรรมเนียมที่เก็บจริง (actual_value) จาก /fee เป็น % (ข้ามรายการที่หน่วยเป็นบาท)"""
    out: dict[str, float | None] = {k: None for k, _ in FEE_KEYS}
    for fee in (record or {}).get("fees") or []:
        desc = str(fee.get("description") or "")
        unit = str(fee.get("unit") or "")
        if "%" not in unit:
            continue
        for key, needle in FEE_KEYS:
            if needle.lower() in desc.lower() and out[key] is None:
                val = to_float(fee.get("actual_value"))
                out[key] = val if val is not None else to_float(fee.get("rate"))
                break
    return out


# ------------------------------------------------------------- fund table
OVERVIEW_FIELDS = {
    "short_code": clean_str,
    "name_th": clean_str,
    "name_en": clean_str,
    "amc_name_en": clean_str,
    "aimc_category_id": clean_str,
    "aimc_category_name_th": clean_str,
    "aimc_category_name_en": clean_str,
    "aimc_broad_category_name_th": clean_str,
    "aimc_broad_category_name_en": clean_str,
    "risk_level": to_float,
    "risk_spectrum": clean_str,
    "fund_tax_type": clean_str,
    "tax_saving_fund": clean_str,
    "dividend_policy": clean_str,
    "minimum_initial": to_float,
    "minimum_subsequent": to_float,
    "real_front_end_fee": to_float,
    "real_back_end_fee": to_float,
    "real_management_fee": to_float,
    "maximum_front_end_fee": to_float,
    "maximum_back_end_fee": to_float,
    "maximum_management_fee": to_float,
    "net_expense_ratio": to_float,
    "inception_date": to_date,
    "fund_fact_sheet": clean_str,
    "investment_strategy": clean_str,
    "fund_short_desc": clean_str,
    "main_feeder_fund": clean_str,
    "sec_fund_status": clean_str,
    "sec_is_active": to_bool,
    "is_nter_pick": to_bool,
}

PERIODS = ("1w", "1m", "3m", "6m", "1y", "3y", "5y", "10y")


def _perf_fields(perf: dict) -> dict:
    out: dict[str, Any] = {
        "net_assets": clean_net_assets(perf.get("net_assets")),
        "nav_date": to_date(perf.get("data_date") or perf.get("day_end_date")),
    }
    for p in PERIODS:
        out[f"return_{p}"] = to_float(perf.get(f"total_return_{p}"))
        out[f"return_avg_{p}"] = to_float(perf.get(f"total_return_avg_{p}"))
    for p in ("1y", "3y", "5y", "10y"):
        out[f"std_{p}"] = to_float(perf.get(f"std_{p}"))
        out[f"sharpe_{p}"] = to_float(perf.get(f"sharpe_ratio_{p}"))
        out[f"max_drawdown_{p}"] = to_float(perf.get(f"max_drawdown_{p}"))
    return out


def returns_by_year(perf: dict) -> list[dict]:
    rows = []
    for item in perf.get("returns_year") or []:
        if not isinstance(item, dict):
            continue
        year, value = item.get("year"), to_float(item.get("value"))
        if year is not None and value is not None:
            rows.append({"year": int(year), "value": value})
    return sorted(rows, key=lambda r: r["year"])


def build_fund_table(
    overview: list[dict],
    performance: list[dict] | None = None,
    fees: list[dict] | None = None,
    active_only: bool = True,
) -> pd.DataFrame:
    """รวม overview + performance + fee เป็นตารางกองละหนึ่งแถว (index = fund_id)"""
    perf_by_id = {r["fund_id"]: r for r in performance or [] if r.get("fund_id")}
    fee_by_id = {r["fund_id"]: r for r in fees or [] if r.get("fund_id")}

    rows = []
    for ov in overview:
        fid = ov.get("fund_id")
        if not fid:
            continue
        row: dict[str, Any] = {"fund_id": fid}
        for field, fn in OVERVIEW_FIELDS.items():
            row[field] = fn(ov.get(field))
        row.update(_perf_fields(perf_by_id.get(fid, {})))
        for k, v in parse_fees(fee_by_id.get(fid, {})).items():
            row[f"fee_{k}"] = v
        # ถ้า /fee ไม่มีข้อมูล ใช้ค่าจาก overview แทน
        row["fee_front_end"] = _first(row["fee_front_end"], row["real_front_end_fee"])
        row["fee_back_end"] = _first(row["fee_back_end"], row["real_back_end_fee"])
        row["fee_management"] = _first(row["fee_management"], row["real_management_fee"])
        row["fee_total_expense"] = _first(row["fee_total_expense"], row["net_expense_ratio"])
        row["tax_type"] = row["fund_tax_type"] or _tax_from_saving(row["tax_saving_fund"])
        rows.append(row)

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df.drop_duplicates("fund_id", keep="last")
    if active_only:
        df = filter_active(df)
    return df.set_index("fund_id").sort_index()


def filter_active(df: pd.DataFrame) -> pd.DataFrame:
    """ตัดกองที่ sec_is_active เป็นเท็จ (ค่าว่างถือว่ายังเปิดอยู่)"""
    if "sec_is_active" not in df.columns:
        return df
    return df[df["sec_is_active"].map(lambda v: v is not False)].copy()


def _first(*values):
    for v in values:
        if v is not None and not (isinstance(v, float) and math.isnan(v)):
            return v
    return None


def _tax_from_saving(value: str | None) -> str | None:
    """'RMF - Equity' -> 'RMF'"""
    if not value:
        return None
    return value.split(" - ")[0].strip() or None
