"""รายชื่อกองทุน, overview, ค่าธรรมเนียม และผลตอบแทน -> data/raw/*.jsonl

ไฟล์ raw เก็บ field `data` ของ API ตามเดิม (ไม่แปลง) หนึ่งกองต่อหนึ่งบรรทัด
เรียงตาม fund_id เพื่อให้ git diff เล็กและว่างเมื่อข้อมูลไม่เปลี่ยน

การวนดึงทีละกอง (และการหยุด/ทำต่อ) อยู่ใน scraper/run.py
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterable

from . import config, storage
from .client import FinnomenaClient, StopRun

log = logging.getLogger(__name__)

FUND_LIST_FILE = config.RAW_DIR / "fund_list.jsonl"
OVERVIEW_FILE = config.RAW_DIR / "overview.jsonl"
FEES_FILE = config.RAW_DIR / "fees.jsonl"
PERFORMANCE_FILE = config.RAW_DIR / "performance.jsonl"


def fetch_fund_list(client: FinnomenaClient) -> tuple[list[dict], list[dict]]:
    """ดึงรายชื่อกองทั้งหมด ถ้าพลาดจะใช้ไฟล์เดิมแทน (StopRun ส่งต่อให้ผู้เรียก)"""
    try:
        funds = client.fund_list()
    except StopRun:
        raise
    except Exception as e:  # noqa: BLE001
        old = storage.read_jsonl(FUND_LIST_FILE)
        log.error("ดึง fund list ไม่สำเร็จ ใช้ไฟล์เดิม %d กอง: %s", len(old), e)
        return old, [{"step": "fund_list", "fund_id": None, "error": f"{type(e).__name__}: {e}"[:300]}]

    records = []
    for f in funds:
        fid = f.get("id") or f.get("fund_id")
        if not fid:
            continue
        rec = dict(f)
        rec["fund_id"] = fid
        rec.pop("id", None)
        records.append(rec)
    storage.write_jsonl(FUND_LIST_FILE, records)
    log.info("fund list: %d กอง", len(records))
    return records, []


def store(path: Path, results: dict[str, dict], keep_ids: Iterable[str] | None) -> int:
    """รวมผลรอบนี้กับไฟล์เดิม (กองที่ไม่ได้ดึงหรือพลาดยังใช้ของเดิม) แล้วเขียน คืนจำนวนกองในไฟล์"""
    merged = storage.merge_records(storage.read_jsonl(path), results, keep_ids=keep_ids)
    storage.write_jsonl(path, merged)
    return len(merged)
