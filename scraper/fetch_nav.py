"""ดึง NAV รายวันแบบ incremental: ขอเฉพาะช่วงที่ยังไม่มีในไฟล์ data/nav/{fund_id}.csv

ไฟล์ NAV เก็บแค่ date, value, amount (indicator คำนวณตอน build เพื่อให้ repo ไม่บวม)
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

import pandas as pd

from . import config, storage
from .client import FinnomenaClient, fetch_all

log = logging.getLogger(__name__)

# range ที่ API รองรับ กับจำนวนวันปฏิทินที่ครอบคลุมได้แน่นอน (เผื่อขอบไว้)
RANGES: list[tuple[str, int]] = [("1W", 6), ("1M", 27), ("3M", 85), ("1Y", 360)]


def nav_path(fund_id: str, nav_dir: Path | None = None) -> Path:
    return (nav_dir or config.NAV_DIR) / f"{fund_id}.csv"


def choose_range(last_date: str | None, today: date) -> str:
    """เลือก range ที่เล็กที่สุดที่ยังครอบคลุมตั้งแต่วันล่าสุดที่มีถึงวันนี้"""
    if not last_date:
        return "MAX"
    try:
        gap = (today - date.fromisoformat(last_date[:10])).days
    except ValueError:
        return "MAX"
    for name, days in RANGES:
        if gap <= days:
            return name
    return "MAX"


def navs_to_frame(navs: list[dict]) -> pd.DataFrame:
    if not navs:
        return pd.DataFrame(columns=storage.NAV_COLUMNS)
    df = pd.DataFrame(navs)
    for col in storage.NAV_COLUMNS:
        if col not in df.columns:
            df[col] = pd.NA
    df = df[storage.NAV_COLUMNS].copy()
    df["date"] = df["date"].astype(str).str[:10]
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    return df.dropna(subset=["value"])


def merge_nav(existing: pd.DataFrame, new: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """เพิ่มเฉพาะวันที่ยังไม่มีในไฟล์ คืน (df ใหม่, จำนวนแถวที่เพิ่ม)"""
    if existing.empty:
        merged = new.sort_values("date").drop_duplicates("date", keep="last")
        return merged.reset_index(drop=True), len(merged)
    have = set(existing["date"].astype(str))
    add = new[~new["date"].isin(have)]
    if add.empty:
        return existing, 0
    merged = pd.concat([existing, add], ignore_index=True)
    merged = merged.sort_values("date").drop_duplicates("date", keep="first").reset_index(drop=True)
    return merged, len(add)


def update_fund_nav(
    client: FinnomenaClient,
    fund_id: str,
    today: date,
    latest_available: str | None = None,
    nav_dir: Path | None = None,
) -> dict:
    """อัปเดต NAV ของหนึ่งกอง

    latest_available: วันที่ NAV ล่าสุดที่ API มี (จาก performance.data_date) ถ้าไฟล์มีถึงวันนั้นแล้ว
    จะข้ามไม่ยิง request เลย
    """
    path = nav_path(fund_id, nav_dir)
    existing = storage.read_nav(path)
    last = existing["date"].max() if not existing.empty else None

    if last and latest_available and str(latest_available)[:10] <= last:
        return {"status": "up_to_date", "new_rows": 0, "last_date": last}

    range_ = choose_range(last, today)
    new = navs_to_frame(client.fund_nav(fund_id, range_))
    merged, added = merge_nav(existing, new)
    if added:
        storage.write_nav(path, merged)
    return {
        "status": "updated" if added else "no_new_data",
        "new_rows": added,
        "range": range_,
        "last_date": merged["date"].max() if not merged.empty else None,
    }


def update_all(
    client: FinnomenaClient,
    ids: list[str],
    today: date | None = None,
    latest_dates: dict[str, str] | None = None,
    nav_dir: Path | None = None,
    workers: int = config.WORKERS,
) -> tuple[dict, list[dict]]:
    today = today or date.today()
    latest_dates = latest_dates or {}

    results, errors = fetch_all(
        ids,
        lambda fid: update_fund_nav(client, fid, today, latest_dates.get(fid), nav_dir),
        step="nav",
        workers=workers,
    )
    summary = {"ok": len(results), "failed": len(errors), "updated": 0, "up_to_date": 0, "no_new_data": 0, "new_rows": 0}
    last_dates = []
    for r in results.values():
        summary[r["status"]] = summary.get(r["status"], 0) + 1
        summary["new_rows"] += r["new_rows"]
        if r.get("last_date"):
            last_dates.append(r["last_date"])
    summary["latest_nav_date"] = max(last_dates) if last_dates else None
    return summary, errors
