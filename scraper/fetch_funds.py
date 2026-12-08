"""ดึงรายชื่อกองทุน, overview, ค่าธรรมเนียม และผลตอบแทน แล้วเก็บเป็น data/raw/*.jsonl

ไฟล์ raw เก็บ field `data` ของ API ตามเดิม (ไม่แปลง) หนึ่งกองต่อหนึ่งบรรทัด
เรียงตาม fund_id เพื่อให้ git diff เล็กและว่างเมื่อข้อมูลไม่เปลี่ยน
"""

from __future__ import annotations

import logging
from typing import Iterable

from . import config, storage
from .client import FinnomenaClient, fetch_all

log = logging.getLogger(__name__)

FUND_LIST_FILE = config.RAW_DIR / "fund_list.jsonl"
OVERVIEW_FILE = config.RAW_DIR / "overview.jsonl"
FEES_FILE = config.RAW_DIR / "fees.jsonl"
PERFORMANCE_FILE = config.RAW_DIR / "performance.jsonl"


def fetch_fund_list(client: FinnomenaClient) -> tuple[list[dict], list[dict]]:
    """ดึงรายชื่อกองทั้งหมด ถ้าพลาดจะใช้ไฟล์เดิมแทน"""
    try:
        funds = client.fund_list()
    except Exception as e:  # noqa: BLE001
        old = storage.read_jsonl(FUND_LIST_FILE)
        log.error("ดึง fund list ไม่สำเร็จ ใช้ไฟล์เดิม %d กอง: %s", len(old), e)
        return old, [{"step": "fund_list", "fund_id": None, "error": f"{type(e).__name__}: {e}"}]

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


def _fetch_and_store(
    client_fn,
    ids: Iterable[str],
    path,
    step: str,
    keep_ids: Iterable[str] | None,
    workers: int,
) -> tuple[dict, list[dict]]:
    results, errors = fetch_all(ids, client_fn, step=step, workers=workers)
    old = storage.read_jsonl(path)
    merged = storage.merge_records(old, results, keep_ids=keep_ids)
    storage.write_jsonl(path, merged)
    return {"ok": len(results), "failed": len(errors), "stored": len(merged)}, errors


def fetch_overviews(client, ids, keep_ids=None, workers=config.WORKERS):
    return _fetch_and_store(client.fund_overview, ids, OVERVIEW_FILE, "overview", keep_ids, workers)


def fetch_fees(client, ids, keep_ids=None, workers=config.WORKERS):
    return _fetch_and_store(client.fund_fee, ids, FEES_FILE, "fee", keep_ids, workers)


def fetch_performance(client, ids, keep_ids=None, workers=config.WORKERS):
    return _fetch_and_store(client.fund_performance, ids, PERFORMANCE_FILE, "performance", keep_ids, workers)
