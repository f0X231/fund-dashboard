"""จุดเริ่มต้นของงานดึงข้อมูล

    python -m scraper.run daily     # ผลตอบแทน + NAV (incremental) ทีละกอง
    python -m scraper.run weekly    # รายชื่อกอง, overview, ค่าธรรมเนียม, พอร์ต ทีละกอง
    python -m scraper.run all       # weekly แล้วต่อด้วย daily
    python -m scraper.run build     # สร้าง JSON สำหรับเว็บ

ตัวเลือก: --limit N (ทดสอบกับ N กองแรก), --funds F1,F2 (เฉพาะกองที่ระบุ)
โหมดทดสอบ (--limit/--funds) ไม่แตะจุดที่ค้างไว้ของรอบปกติ

เรียก API ทีละ request แบบเว้นระยะ (ดู client.py) งานหนึ่งรอบใช้เวลาเกิน 6 ชั่วโมงที่ GitHub Actions
ให้ได้ จึงแบ่งเป็น "cycle": แต่ละครั้งที่รันจะทำต่อจากกองที่ค้างไว้ จนหมดเวลา (FINNOMENA_TIME_BUDGET_MIN)
หรือโดน 429 ติดกันหลายครั้ง แล้วบันทึกจุดที่ค้างใน data/meta/last_run.json (resume.<job>)

exit code: 0 = ปกติ (รวมถึงหยุดเพราะหมดเวลา), 2 = ทุก request ล้มเหลว, 3 = หยุดเพราะโดน rate limit
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import date, datetime, timezone
from typing import Callable

from . import config, cycle, storage
from .clean import to_bool, to_date
from .client import FetchError, FinnomenaClient, StopRun
from .fetch_funds import (
    FEES_FILE, FUND_LIST_FILE, OVERVIEW_FILE, PERFORMANCE_FILE,
    fetch_fund_list, store,
)
from .fetch_nav import update_fund_nav
from .fetch_portfolio import PORTFOLIO_FILE

log = logging.getLogger("scraper")

EXIT_OK, EXIT_ALL_FAILED, EXIT_RATE_LIMITED = 0, 2, 3


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


class JobRun:
    """ผลและข้อผิดพลาดของงานหนึ่งรอบ"""

    def __init__(self, job: str):
        self.job = job
        self.results: dict[str, dict[str, dict]] = {}
        self.steps: dict[str, dict[str, int]] = {}
        self.errors: list[dict] = []

    def step(self, name: str, fid: str, fn: Callable[[], object]):
        """เรียก fn หนึ่งครั้ง; FetchError ของกองนี้ถูกบันทึกแล้วข้าม ส่วน StopRun ส่งต่อให้หยุดทั้งรอบ"""
        counts = self.steps.setdefault(name, {"ok": 0, "failed": 0})
        try:
            out = fn()
        except StopRun:
            raise
        except Exception as e:  # noqa: BLE001 - กองเดียวพลาดต้องไม่ทำให้ทั้งงานล้ม
            counts["failed"] += 1
            self.errors.append({"step": name, "fund_id": fid, "error": f"{type(e).__name__}: {e}"[:300]})
            return None
        counts["ok"] += 1
        return out

    def keep(self, name: str, fid: str, data):
        if data:
            self.results.setdefault(name, {})[fid] = data


def process_weekly(client: FinnomenaClient, run: JobRun, fid: str, stored_overview: dict) -> None:
    ov = run.step("overview", fid, lambda: client.fund_overview(fid))
    run.keep("overview", fid, ov)
    if to_bool((ov or stored_overview.get(fid) or {}).get("sec_is_active")) is False:
        return  # กองปิดแล้ว ไม่ต้องดึงค่าธรรมเนียมและพอร์ต
    run.keep("fee", fid, run.step("fee", fid, lambda: client.fund_fee(fid)))
    run.keep("portfolio", fid, run.step("portfolio", fid, lambda: client.fund_portfolio(fid)))


def process_daily(client: FinnomenaClient, run: JobRun, fid: str, stored_latest: dict, today: date) -> None:
    perf = run.step("performance", fid, lambda: client.fund_performance(fid))
    run.keep("performance", fid, perf)
    latest = to_date(perf.get("data_date")) if perf else stored_latest.get(fid)
    res = run.step("nav", fid, lambda: update_fund_nav(client, fid, today, latest))
    if res:
        nav = run.steps["nav"]
        nav[res["status"]] = nav.get(res["status"], 0) + 1
        nav["new_rows"] = nav.get("new_rows", 0) + res["new_rows"]


FILES = {
    "overview": OVERVIEW_FILE,
    "fee": FEES_FILE,
    "portfolio": PORTFOLIO_FILE,
    "performance": PERFORMANCE_FILE,
}


def _select(ids: list[str], args) -> list[str]:
    if args.funds:
        return [f.strip() for f in args.funds.split(",") if f.strip()]
    return ids[: args.limit] if args.limit else ids


def _inactive_ids() -> set[str]:
    return {
        r["fund_id"] for r in storage.read_jsonl(OVERVIEW_FILE)
        if r.get("fund_id") and to_bool(r.get("sec_is_active")) is False
    }


def run_job(job: str, client: FinnomenaClient, args, last_run: dict) -> tuple[dict, dict | None, int]:
    """รันงานหนึ่งรอบ คืน (รายงานสำหรับ last_run.jobs, resume state ใหม่หรือ None, exit code)"""
    started, t0 = _now(), time.monotonic()
    stats_before = client.stats.copy()
    run = JobRun(job)
    test_mode = bool(args.funds or args.limit)
    stopped: str | None = None
    stop_message: str | None = None
    processed = 0
    todo: list[str] = []
    state: dict | None = None

    try:
        if job == "weekly":
            records, errs = fetch_fund_list(client)
            run.errors.extend(errs)
        else:
            records = storage.read_jsonl(FUND_LIST_FILE)
            if not records:
                records, errs = fetch_fund_list(client)
                run.errors.extend(errs)
        listed = sorted({r["fund_id"] for r in records if r.get("fund_id")})
        inactive = set() if job == "weekly" else _inactive_ids()  # read overview.jsonl once
        candidates = [f for f in listed if f not in inactive]

        if test_mode:
            todo = _select(candidates, args)
        else:
            todo, state = cycle.plan(candidates, (last_run.get("resume") or {}).get(job), _now(),
                                     config.CYCLE_MIN_GAP_HOURS.get(job, 12))
            if not todo:
                log.info("%s: รอบล่าสุดครบแล้วเมื่อ %s ยังไม่ถึงเวลาเริ่มรอบใหม่", job, state.get("completed_at"))

        stored_overview = {r["fund_id"]: r for r in storage.read_jsonl(OVERVIEW_FILE) if r.get("fund_id")}
        stored_latest = {
            r["fund_id"]: to_date(r.get("data_date"))
            for r in storage.read_jsonl(PERFORMANCE_FILE) if r.get("fund_id")
        }
        today = date.today()

        for fid in todo:
            remaining = client.throttle.remaining()
            if remaining is not None and remaining < config.STOP_RESERVE_SEC:
                stopped, stop_message = "time_budget", "time budget used up"
                break
            if job == "weekly":
                process_weekly(client, run, fid, stored_overview)
            else:
                process_daily(client, run, fid, stored_latest, today)
            processed += 1
            if processed % 100 == 0:
                log.info("[%s] %d/%d funds, %d requests, %d errors",
                         job, processed, len(todo), client.stats.requests, len(run.errors))
    except StopRun as e:
        stopped, stop_message = e.reason, str(e)
        log.warning("%s: หยุดรอบนี้ (%s): %s", job, e.reason, e)
    finally:
        # outside test mode, drop funds that are no longer listed; failed or unvisited funds keep old data
        listed_now = sorted(r["fund_id"] for r in storage.read_jsonl(FUND_LIST_FILE) if r.get("fund_id"))
        keep_ids = None if test_mode or not listed_now else listed_now
        for name, results in run.results.items():
            run.steps.setdefault(name, {})["stored"] = store(FILES[name], results, keep_ids)

    new_state = None
    # update the cursor when we worked, stopped, or an in-progress cycle had nothing left
    if not test_mode and state is not None and (todo or stopped or state.get("next_fund_id")):
        new_state = cycle.advance(state, processed, todo[processed:] if stopped else [], stopped, _now())

    requests_made = client.stats.requests - stats_before.requests
    ok_calls = sum(c.get("ok", 0) for c in run.steps.values())
    if stopped == "rate_limited":
        code = EXIT_RATE_LIMITED
    elif requests_made and not ok_calls and run.errors:
        code = EXIT_ALL_FAILED
    else:
        code = EXIT_OK

    report = {
        "started_at": started.isoformat(),
        "finished_at": _now().isoformat(),
        "duration_sec": round(time.monotonic() - t0),
        "mode": "test" if test_mode else "cycle",
        "funds_planned": len(todo),
        "funds_processed": processed,
        "stopped_reason": stopped,
        "stop_message": stop_message,
        "steps": run.steps,
        "stats": client.stats.minus(stats_before),
        "error_count": len(run.errors),
        "errors": run.errors[: config.MAX_LOGGED_ERRORS],
    }
    return report, new_state, code


def write_last_run(last: dict, job: str, report: dict, state: dict | None) -> dict:
    overview = storage.read_jsonl(OVERVIEW_FILE)
    listed = storage.read_jsonl(FUND_LIST_FILE)
    active = [r for r in overview if to_bool(r.get("sec_is_active")) is not False]
    perf_dates = [d for d in (to_date(r.get("data_date")) for r in storage.read_jsonl(PERFORMANCE_FILE)) if d]
    data_date = max(filter(None, [max(perf_dates) if perf_dates else None, last.get("data_date")]), default=None)

    jobs = dict(last.get("jobs") or {})
    jobs[job] = report
    resume = dict(last.get("resume") or {})
    if state is not None:
        resume[job] = state
    out = {
        "updated_at": _now().isoformat(),
        "data_date": data_date,
        "fund_count": len(listed),
        "active_fund_count": len(active) if overview else None,
        "resume": resume,
        "jobs": jobs,
    }
    storage.atomic_write_text(config.LAST_RUN_FILE, json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("job", choices=["daily", "weekly", "all", "build"])
    ap.add_argument("--limit", type=int, default=0, help="ทดสอบกับ N กองแรก")
    ap.add_argument("--funds", default="", help="fund_id คั่นด้วย comma")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.job == "build":
        from .build_site_data import build
        build()
        return EXIT_OK

    client = FinnomenaClient()  # one Session and one throttle for the whole run
    if config.TIME_BUDGET_MIN > 0:
        client.throttle.deadline = client.throttle.clock() + config.TIME_BUDGET_MIN * 60
    log.info("user-agent=%r settings=%s budget=%s min", config.USER_AGENT, client.settings, config.TIME_BUDGET_MIN)

    exit_code = EXIT_OK
    for job in (["weekly", "daily"] if args.job == "all" else [args.job]):
        last = storage.read_json(config.LAST_RUN_FILE, default={}) or {}
        report, state, code = run_job(job, client, args, last)
        write_last_run(last, job, report, state)
        log.info("%s เสร็จ: processed %d/%d, stopped=%s, stats=%s, errors=%d",
                 job, report["funds_processed"], report["funds_planned"], report["stopped_reason"],
                 report["stats"], report["error_count"])
        exit_code = max(exit_code, code)
        if code == EXIT_RATE_LIMITED:
            break  # don't start the next job while the API is asking us to slow down
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
