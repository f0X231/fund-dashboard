"""ค่าตั้งค่าและ path ที่ใช้ร่วมกันทั้งโปรเจค (ปรับได้ผ่าน environment variable)"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.environ.get("FD_ROOT", Path(__file__).resolve().parent.parent))

DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
NAV_DIR = DATA_DIR / "nav"
META_DIR = DATA_DIR / "meta"
LAST_RUN_FILE = META_DIR / "last_run.json"

SITE_DATA_DIR = ROOT / "web" / "public" / "data"

API_BASE = "https://www.finnomena.com/fn3/api/fund"


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


# ระยะห่างขั้นต่ำระหว่าง request (วินาที) ใช้ร่วมกันทุก thread
MIN_INTERVAL = _env_float("FD_MIN_INTERVAL", 0.35)
# จำนวน thread ที่ยิง request พร้อมกัน (ยังถูกจำกัดด้วย MIN_INTERVAL)
WORKERS = _env_int("FD_WORKERS", 3)
TIMEOUT = _env_float("FD_TIMEOUT", 20)
MAX_RETRIES = _env_int("FD_MAX_RETRIES", 4)
BACKOFF_BASE = _env_float("FD_BACKOFF_BASE", 2.0)
# เมื่อโดน 429 ให้รออย่างน้อยกี่วินาที (ถ้า server ไม่ส่ง Retry-After มา)
RATE_LIMIT_WAIT = _env_float("FD_RATE_LIMIT_WAIT", 60)

# จำนวนแถวท้ายสุดของ indicator ที่ส่งไปหน้าเว็บ (ประมาณ 2 ปีทำการ)
SITE_INDICATOR_ROWS = _env_int("FD_SITE_INDICATOR_ROWS", 500)
# เก็บ error ใน last_run.json สูงสุดกี่รายการ (นับจำนวนจริงไว้แยก)
MAX_LOGGED_ERRORS = 300

USER_AGENT = "Mozilla/5.0 (compatible; fund-dashboard/1.0; +https://github.com/)"
