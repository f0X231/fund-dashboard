"""สร้าง JSON ขนาดเล็กสำหรับเว็บที่ web/public/data/

ไฟล์ที่ได้ (สร้างตอน deploy ไม่ commit ลง repo):
- meta.json            วันที่อัปเดตล่าสุด, วันที่ข้อมูล, จำนวนกอง
- funds.json           กองที่ active ทั้งหมดสำหรับตาราง/กราฟ (columnar: {columns, rows})
- filters.json         ตัวเลือกสำหรับ filter (ประเภท, บลจ., ความเสี่ยง, ภาษี)
- market.json          สรุปตามประเภทและ บลจ.
- funds/{fund_id}.json รายละเอียดกอง + พอร์ต + ผลตอบแทนแต่ละช่วงและรายปี
- nav/{fund_id}.json   NAV รายวัน + EMA, MACD, RSI, Stochastic, Bollinger (เฉพาะกองที่มีไฟล์ NAV)

    python -m scraper.build_site_data
"""

from __future__ import annotations

import logging
import math
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import clean, config, storage
from .fetch_funds import FEES_FILE, OVERVIEW_FILE, PERFORMANCE_FILE
from .fetch_nav import nav_path
from .fetch_portfolio import PORTFOLIO_FILE
from .indicators import add_indicators

log = logging.getLogger(__name__)

SCREENER_COLUMNS = [
    "short_code", "name_th", "amc_name_en", "aimc_category_name_th", "aimc_broad_category_name_th",
    "risk_level", "tax_type", "dividend_policy",
    "fee_front_end", "fee_back_end", "fee_management", "fee_total_expense",
    "return_1m", "return_3m", "return_6m", "return_1y", "return_3y", "return_5y", "return_10y",
    "std_1y", "std_3y", "std_5y", "sharpe_1y", "sharpe_3y", "max_drawdown_1y",
    "net_assets", "nav_date", "nav", "rsi14", "above_ema200_streak", "macd_hist_streak", "has_nav",
]

DETAIL_FIELDS = [
    "short_code", "name_th", "name_en", "amc_name_en", "aimc_category_id", "aimc_category_name_th",
    "aimc_category_name_en", "aimc_broad_category_name_th", "risk_level", "risk_spectrum", "tax_type",
    "tax_saving_fund", "dividend_policy", "minimum_initial", "minimum_subsequent",
    "fee_front_end", "fee_back_end", "fee_management", "fee_total_expense", "fee_switch_in", "fee_switch_out",
    "maximum_front_end_fee", "maximum_back_end_fee", "maximum_management_fee",
    "inception_date", "fund_fact_sheet", "investment_strategy", "fund_short_desc", "main_feeder_fund",
    "net_assets", "nav_date",
]

INDICATOR_COLUMNS = {
    "EMA20": 4, "EMA50": 4, "EMA90": 4, "EMA200": 4,
    "Bollinger_Upper": 4, "Bollinger_Mid": 4, "Bollinger_Lower": 4,
    "MACD": 5, "MACD_Signal": 5, "MACD_Histogram": 5,
    "RSI14": 2, "RSI_Signal": 2, "%K": 2, "%D": 2,
}


def _num(v: Any, digits: int = 4) -> float | int | None:
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    r = round(f, digits)
    return int(r) if r == int(r) and abs(r) < 1e15 else r


def _jsonable(v: Any) -> Any:
    if isinstance(v, (float, np.floating, int, np.integer)) and not isinstance(v, bool):
        return _num(v)
    if isinstance(v, np.bool_):
        return bool(v)
    if v is pd.NA or (isinstance(v, float) and math.isnan(v)):
        return None
    return v


# ------------------------------------------------------------------- NAV
def nav_payload(nav: pd.DataFrame, indicator_rows: int) -> tuple[dict, dict]:
    """คืน (payload สำหรับไฟล์กอง, snapshot ล่าสุดสำหรับ screener)

    วันที่เข้ารหัสเป็นระยะห่าง (วัน) จากแถวก่อนหน้า เพื่อลดขนาดไฟล์
    t0 = วันแรก, dt[i] = จำนวนวันจากแถว i-1 (dt[0] = 0)
    """
    nav = nav.dropna(subset=["value"]).sort_values("date").reset_index(drop=True)
    if nav.empty:
        return {}, {}
    ind = add_indicators(nav)
    dates = pd.to_datetime(nav["date"])
    dt = dates.diff().dt.days.fillna(0).astype(int).tolist()

    tail = ind.tail(indicator_rows)
    payload = {
        "t0": nav["date"].iloc[0],
        "dt": dt,
        "v": [_num(x, 4) for x in nav["value"]],
        "ind_from": int(len(nav) - len(tail)),
        "ind": {col: [_num(x, d) for x in tail[col]] for col, d in INDICATOR_COLUMNS.items()},
    }
    last = ind.iloc[-1]
    snapshot = {
        "nav": _num(last["value"], 4),
        "nav_last_date": nav["date"].iloc[-1],
        "rsi14": _num(last["RSI14"], 1),
        "above_ema200_streak": int(last["Above_EMA200_Streak"]),
        "macd_hist_streak": int(last["MACD_Hist_Streak"]),
    }
    return payload, snapshot


# ------------------------------------------------------------- portfolio
def _section_by_fund(df: pd.DataFrame, limit: int | None = None) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if df.empty:
        return out
    for fid, g in df.groupby("fund_id", sort=False):
        g = g.sort_values("rank")
        if limit:
            g = g.head(limit)
        out[fid] = {
            "date": g["data_date"].dropna().iloc[0] if g["data_date"].notna().any() else None,
            "items": [[n, _num(p, 2)] for n, p in zip(g["name"], g["percent"])],
        }
    return out


# ------------------------------------------------------------------ market
def _group_stats(df: pd.DataFrame, by: str) -> list[dict]:
    rows = []
    for key, g in df.groupby(by, dropna=True):
        rows.append({
            "key": key,
            "count": int(len(g)),
            "net_assets": _num(g["net_assets"].sum(min_count=1), 0),
            "median_return_1y": _num(g["return_1y"].median(), 2),
            "median_return_3y": _num(g["return_3y"].median(), 2),
            "median_return_5y": _num(g["return_5y"].median(), 2),
        })
    return sorted(rows, key=lambda r: (-(r["net_assets"] or 0), -r["count"]))


def category_year_averages(funds: pd.DataFrame, yearly: dict[str, list[dict]]) -> dict[str, dict[int, float]]:
    """ค่าเฉลี่ยผลตอบแทนรายปีของแต่ละ aimc category"""
    rows = [
        {"cat": funds.at[fid, "aimc_category_id"], "year": r["year"], "value": r["value"]}
        for fid, items in yearly.items() if fid in funds.index
        for r in items
    ]
    if not rows:
        return {}
    df = pd.DataFrame(rows).dropna(subset=["cat"])
    out: dict[str, dict[int, float]] = {}
    for (cat, year), g in df.groupby(["cat", "year"]):
        out.setdefault(cat, {})[int(year)] = _num(g["value"].mean(), 2)
    return out


# ------------------------------------------------------------------- main
def build(out_dir: Path | None = None, indicator_rows: int = config.SITE_INDICATOR_ROWS) -> dict:
    out_dir = out_dir or config.SITE_DATA_DIR
    overview = storage.read_jsonl(OVERVIEW_FILE)
    performance = storage.read_jsonl(PERFORMANCE_FILE)
    fees = storage.read_jsonl(FEES_FILE)
    portfolio = storage.read_jsonl(PORTFOLIO_FILE)
    if not overview:
        raise SystemExit("ไม่พบ data/raw/overview.jsonl ให้รัน weekly หรือ import_legacy ก่อน")

    funds = clean.build_fund_table(overview, performance, fees, active_only=True)
    log.info("กองที่ active: %d", len(funds))

    port = clean.portfolio_tables([p for p in portfolio if p.get("fund_id") in funds.index])
    sections = {
        "asset": _section_by_fund(port["asset_allocation"]),
        "sector": _section_by_fund(port["global_stock_sector"]),
        "region": _section_by_fund(port["region"]),
        "market": _section_by_fund(port["market"]),
        "top_holdings": _section_by_fund(port["top_holdings"], limit=10),
    }
    yearly = {p["fund_id"]: clean.returns_by_year(p) for p in performance if p.get("fund_id")}
    cat_avg = category_year_averages(funds, yearly)

    funds_dir, nav_dir = out_dir / "funds", out_dir / "nav"
    for d in (funds_dir, nav_dir):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    snapshots: dict[str, dict] = {}
    nav_count = 0
    for fid, row in funds.iterrows():
        nav_file = nav_path(fid)
        nav_data, snap = ({}, {})
        if nav_file.exists():
            try:
                nav_data, snap = nav_payload(storage.read_nav(nav_file), indicator_rows)
                nav_count += bool(nav_data)
            except Exception as e:  # noqa: BLE001 - ไฟล์เสียกองเดียวไม่ควรทำให้ build ล้ม
                log.warning("คำนวณ NAV ของ %s ไม่ได้: %s", fid, e)
        snapshots[fid] = snap
        if nav_data:
            storage.write_json(nav_dir / f"{fid}.json", {"fund_id": fid, **nav_data}, compact=True)

        cat = row.get("aimc_category_id")
        avg = cat_avg.get(cat, {})
        detail = {
            "fund_id": fid,
            **{k: _jsonable(row.get(k)) for k in DETAIL_FIELDS},
            "performance": {
                p: {"fund": _jsonable(row.get(f"return_{p}")), "category_avg": _jsonable(row.get(f"return_avg_{p}"))}
                for p in clean.PERIODS
            },
            "risk": {
                p: {k: _jsonable(row.get(f"{k}_{p}")) for k in ("std", "sharpe", "max_drawdown")}
                for p in ("1y", "3y", "5y", "10y")
            },
            "returns_year": [
                {"year": r["year"], "fund": _num(r["value"], 2), "category_avg": avg.get(r["year"])}
                for r in yearly.get(fid, [])
            ],
            "portfolio": {name: sec.get(fid) for name, sec in sections.items()},
            "has_nav": bool(nav_data),
            "snapshot": snap or None,
        }
        storage.write_json(funds_dir / f"{fid}.json", detail, compact=True)

    # ---------- funds.json (columnar ลดขนาด)
    table = funds.copy()
    for col in ("nav", "rsi14", "above_ema200_streak", "macd_hist_streak"):
        table[col] = [snapshots.get(fid, {}).get(col) for fid in table.index]
    table["has_nav"] = [bool(snapshots.get(fid)) for fid in table.index]
    rows = [[fid] + [_jsonable(r.get(c)) for c in SCREENER_COLUMNS] for fid, r in table.iterrows()]
    storage.write_json(out_dir / "funds.json", {"columns": ["fund_id"] + SCREENER_COLUMNS, "rows": rows}, compact=True)

    # ---------- filters.json
    def _opts(col: str) -> list:
        vals = funds[col].dropna()
        return sorted(vals.unique().tolist(), key=lambda x: (str(x)))

    storage.write_json(out_dir / "filters.json", {
        "broad_categories": _opts("aimc_broad_category_name_th"),
        "categories": _opts("aimc_category_name_th"),
        "amcs": _opts("amc_name_en"),
        "risk_levels": [int(x) for x in _opts("risk_level")],
        "tax_types": _opts("tax_type"),
    }, compact=True)

    # ---------- market.json
    storage.write_json(out_dir / "market.json", {
        "total": {
            "count": int(len(funds)),
            "net_assets": _num(funds["net_assets"].sum(min_count=1), 0),
            "median_return_1y": _num(funds["return_1y"].median(), 2),
            "median_return_3y": _num(funds["return_3y"].median(), 2),
            "median_return_5y": _num(funds["return_5y"].median(), 2),
        },
        "by_broad_category": _group_stats(funds, "aimc_broad_category_name_th"),
        "by_category": _group_stats(funds, "aimc_category_name_th"),
        "by_amc": _group_stats(funds, "amc_name_en"),
        "by_risk": _group_stats(funds.assign(risk=funds["risk_level"].map(lambda x: None if pd.isna(x) else int(x))), "risk"),
        "by_tax_type": _group_stats(funds, "tax_type"),
    }, compact=True)

    # ---------- meta.json (from data/meta/last_run.json)
    last_run = storage.read_json(config.LAST_RUN_FILE, default={}) or {}
    storage.write_json(out_dir / "meta.json", {
        "updated_at": last_run.get("updated_at"),
        "data_date": last_run.get("data_date"),
        "fund_count": int(len(funds)),
        "funds_with_nav": nav_count,
        "source": "Finnomena",
        "source_url": "https://www.finnomena.com",
    }, compact=True)
    stale = out_dir / "last_run.json"  # replaced by meta.json
    if stale.exists():
        stale.unlink()

    summary = {"funds": int(len(funds)), "with_nav": nav_count, "out_dir": str(out_dir)}
    log.info("build เสร็จ: %s", summary)
    return summary


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    build()


if __name__ == "__main__":
    main()
