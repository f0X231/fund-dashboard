"""นำเข้าข้อมูลจาก notebook เดิมครั้งเดียว (seed)

- data/raw/{fund_list,overview,performance,portfolio}.csv -> data/raw/*.jsonl
- data/nav/{fund_id}_nav.csv (มี indicator 26 คอลัมน์) -> data/nav/{fund_id}.csv (date,value,amount)

ไฟล์ต้นฉบับไม่ถูกลบ (อยู่ใน .gitignore) ไฟล์ jsonl ที่มีอยู่แล้วจะไม่ถูกทับ ยกเว้นใช้ --force

    python -m scraper.import_legacy [--force]
"""

from __future__ import annotations

import argparse
import logging

import pandas as pd

from . import config, storage
from .clean import legacy_csv_to_records
from .fetch_nav import navs_to_frame

log = logging.getLogger(__name__)


def import_raw(force: bool = False) -> None:
    fl_csv = config.RAW_DIR / "fund_list.csv"
    fl_out = config.RAW_DIR / "fund_list.jsonl"
    if fl_csv.exists() and (force or not fl_out.exists()):
        df = pd.read_csv(fl_csv).rename(columns={"id": "fund_id"})
        recs = [{k: (None if pd.isna(v) else v) for k, v in r.items()} for r in df.to_dict(orient="records")]
        storage.write_jsonl(fl_out, recs)
        log.info("fund_list: %d", len(recs))

    for name in ("overview", "performance", "portfolio"):
        src = config.RAW_DIR / f"{name}.csv"
        dst = config.RAW_DIR / f"{name}.jsonl"
        if not src.exists() or (dst.exists() and not force):
            continue
        recs = legacy_csv_to_records(pd.read_csv(src, low_memory=False))
        storage.write_jsonl(dst, recs)
        log.info("%s: %d", name, len(recs))


def import_nav(force: bool = False) -> None:
    n = 0
    for src in sorted(config.NAV_DIR.glob("*_nav.csv")):
        fid = src.name[: -len("_nav.csv")]
        dst = config.NAV_DIR / f"{fid}.csv"
        if dst.exists() and not force:
            continue
        df = pd.read_csv(src, usecols=lambda c: c in {"date", "value", "amount"})
        storage.write_nav(dst, navs_to_frame(df.to_dict(orient="records")))
        n += 1
    log.info("nav: แปลง %d ไฟล์", n)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="เขียนทับไฟล์ที่มีอยู่แล้ว")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    import_raw(args.force)
    import_nav(args.force)


if __name__ == "__main__":
    main()
