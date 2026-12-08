"""ค่าตั้งค่าและ path ที่ใช้ร่วมกันทั้งโปรเจค (ปรับได้ผ่าน environment variable)

ค่าที่เกี่ยวกับความสุภาพต่อ API (delay, retry, backoff) อยู่ใน client.PoliteSettings
และตั้งผ่าน FINNOMENA_* env
"""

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

# ระบุตัวตนตรง ๆ ว่าเป็นสคริปต์ของโปรเจคนี้ ไม่ปลอมเป็นเบราว์เซอร์
USER_AGENT = "fund-dashboard-scraper/1.1 (+https://github.com/f0X231/fund-dashboard)"


def env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def env_int(name: str, default: int) -> int:
    try:
        return int(float(os.environ.get(name, default)))
    except ValueError:
        return default


# เวลาสูงสุดของการดึงข้อมูลต่อหนึ่งรอบ (นาที) เมื่อหมดเวลาจะหยุด บันทึกจุดที่ค้าง แล้วรอบถัดไปทำต่อ
# GitHub-hosted runner จำกัดงานละ 360 นาที จึงเผื่อเวลาไว้สำหรับติดตั้งและ commit; 0 = ไม่จำกัด
TIME_BUDGET_MIN = env_float("FINNOMENA_TIME_BUDGET_MIN", 300)
# ถ้าเวลาที่เหลือน้อยกว่านี้ (วินาที) จะไม่เริ่มกองใหม่
STOP_RESERVE_SEC = env_float("FINNOMENA_STOP_RESERVE_SEC", 180)

# รอบ (cycle) ที่ดึงครบทุกกองแล้ว จะเริ่มรอบใหม่ได้เมื่อห่างจากรอบก่อนอย่างน้อยกี่ชั่วโมง
CYCLE_MIN_GAP_HOURS = {
    "daily": env_float("FINNOMENA_DAILY_MIN_GAP_HOURS", 12),
    "weekly": env_float("FINNOMENA_WEEKLY_MIN_GAP_HOURS", 96),
}

# จำนวนแถวท้ายสุดของ indicator ที่ส่งไปหน้าเว็บ (ประมาณ 2 ปีทำการ)
SITE_INDICATOR_ROWS = env_int("FD_SITE_INDICATOR_ROWS", 500)
# เก็บ error ใน last_run.json สูงสุดกี่รายการ (นับจำนวนจริงไว้แยก)
MAX_LOGGED_ERRORS = 300
