"""จุดเริ่มต้นของงานดึงข้อมูล

    python -m scraper.run daily     # ผลตอบแทน + NAV (incremental)
    python -m scraper.run weekly    # รายชื่อกอง, overview, ค่าธรรมเนียม, พอร์ต
    python -m scraper.run all       # weekly แล้วต่อด้วย daily
    python -m scraper.run build     # สร้าง JSON สำหรับเว็บ

ตัวเลือก: --limit N (ทดสอบกับ N กองแรก), --funds F1,F2 (เฉพาะกองที่ระบุ)

กองที่ดึงพลาดจะถูกข้ามและบันทึกใน data/meta/last_run.json งานจะไม่ล้มทั้งงาน
exit code เป็น 2 เฉพาะกรณีที่ทุก request ในขั้นหลักล้มเหลว (เช่น API ล่ม)
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import date, datetime, timezone

from . import config, storage
from .client import FinnomenaClient
from .clean import to_bool, to_date
from .fetch_funds import (
    FUND_LIST_FILE, OVERVIEW_FILE, PERFORMANCE_FILE,
    fetch_fees, fetch_fund_list, fetch_overviews, fetch_performance,
)
from .fetch_nav import update_all
from .fetch_portfolio import fetch_portfolios

log = logging.getLogger("scraper")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _select(ids: list[str], args) -> list[str]:
    if args.funds:
        wanted = [f.strip() for f in args.funds.split(",") if f.strip()]
        return wanted
    if args.limit:
        return ids[: args.limit]
    return ids


def _active_ids(listed: list[str]) -> list[str]:
    """กองที่ยังไม่ถูกปิด: ใช้ sec_is_active จาก overview ถ้ามี"""
    inactive = {
        r["fund_id"] for r in storage.read_jsonl(OVERVIEW_FILE)
        if r.get("fund_id") and to_bool(r.get("sec_is_active")) is False
    }
    return [f for f in listed if f not in inactive]


def _listed_ids(client: FinnomenaClient, errors: list, refresh: bool) -> list[str]:
    if refresh or not FUND_LIST_FILE.exists():
        records, errs = fetch_fund_list(client)
        errors.extend(errs)
    else:
        records = storage.read_jsonl(FUND_LIST_FILE)
    return sorted({r["fund_id"] for r in records if r.get("fund_id")})


def run_weekly(client: FinnomenaClient, args, steps: dict, errors: list) -> bool:
    listed = _listed_ids(client, errors, refresh=True)
    partial = bool(args.funds or args.limit)
    keep = None if partial else listed
    ids = _select(listed, args)
    steps["overview"], errs = fetch_overviews(client, ids, keep_ids=keep, workers=args.workers)
    errors.extend(errs)
    active = _active_ids(ids)
    steps["fee"], errs = fetch_fees(client, active, keep_ids=keep, workers=args.workers)
    errors.extend(errs)
    steps["portfolio"], errs = fetch_portfolios(client, active, keep_ids=keep, workers=args.workers)
    errors.extend(errs)
    return steps["overview"]["ok"] > 0 or not ids


def run_daily(client: FinnomenaClient, args, steps: dict, errors: list) -> bool:
    listed = _listed_ids(client, errors, refresh=False)
    partial = bool(args.funds or args.limit)
    keep = None if partial else listed
    ids = _active_ids(_select(listed, args))

    steps["performance"], errs = fetch_performance(client, ids, keep_ids=keep, workers=args.workers)
    errors.extend(errs)

    latest = {
        r["fund_id"]: to_date(r.get("data_date"))
        for r in storage.read_jsonl(PERFORMANCE_FILE) if r.get("fund_id") and r.get("data_date")
    }
    steps["nav"], errs = update_all(client, ids, today=date.today(), latest_dates=latest, workers=args.workers)
    errors.extend(errs)
    return (steps["nav"]["ok"] + steps["performance"]["ok"]) > 0 or not ids


def write_last_run(job: str, started: str, duration: float, steps: dict, errors: list, requests: int) -> None:
    last = storage.read_json(config.LAST_RUN_FILE, default={}) or {}
    overview = storage.read_jsonl(OVERVIEW_FILE)
    listed = storage.read_jsonl(FUND_LIST_FILE)
    active = [r for r in overview if to_bool(r.get("sec_is_active")) is not False]

    nav_date = (steps.get("nav") or {}).get("latest_nav_date")
    perf_dates = [to_date(r.get("data_date")) for r in storage.read_jsonl(PERFORMANCE_FILE)]
    perf_dates = [d for d in perf_dates if d]
    data_date = max(filter(None, [nav_date, max(perf_dates) if perf_dates else None, last.get("data_date")]), default=None)

    jobs = last.get("jobs", {})
    jobs[job] = {
        "started_at": started,
        "finished_at": _now(),
        "duration_sec": round(duration),
        "requests": requests,
        "steps": steps,
        "error_count": len(errors),
        "errors": errors[: config.MAX_LOGGED_ERRORS],
    }
    out = {
        "updated_at": _now(),
        "data_date": data_date,
        "fund_count": len(listed),
        "active_fund_count": len(active) if overview else None,
        "jobs": jobs,
    }
    storage.atomic_write_text(config.LAST_RUN_FILE, json.dumps(out, ensure_ascii=False, indent=2) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("job", choices=["daily", "weekly", "all", "build"])
    ap.add_argument("--limit", type=int, default=0, help="ทดสอบกับ N กองแรก")
    ap.add_argument("--funds", default="", help="fund_id คั่นด้วย comma")
    ap.add_argument("--workers", type=int, default=config.WORKERS)
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.job == "build":
        from .build_site_data import build
        build()
        return 0

    client = FinnomenaClient()
    exit_code = 0
    jobs = ["weekly", "daily"] if args.job == "all" else [args.job]
    for job in jobs:
        started, t0 = _now(), time.monotonic()
        steps: dict = {}
        errors: list = []
        before = client.request_count
        try:
            ok = (run_weekly if job == "weekly" else run_daily)(client, args, steps, errors)
        except Exception as e:  # noqa: BLE001 - บันทึกไว้ใน last_run แทนการล้มเงียบ ๆ
            log.exception("งาน %s ล้มเหลว", job)
            errors.append({"step": job, "fund_id": None, "error": f"{type(e).__name__}: {e}"[:300]})
            ok = False
        write_last_run(job, started, time.monotonic() - t0, steps, errors, client.request_count - before)
        log.info("%s เสร็จ: %s, error %d รายการ", job, steps, len(errors))
        if not ok:
            exit_code = 2
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
