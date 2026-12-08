"""ดึงข้อมูลพอร์ต (top holdings, สัดส่วนสินทรัพย์, อุตสาหกรรม, ภูมิภาค) เก็บที่ data/raw/portfolio.jsonl"""

from __future__ import annotations

from . import config
from .fetch_funds import _fetch_and_store

PORTFOLIO_FILE = config.RAW_DIR / "portfolio.jsonl"


def fetch_portfolios(client, ids, keep_ids=None, workers=config.WORKERS):
    return _fetch_and_store(client.fund_portfolio, ids, PORTFOLIO_FILE, "portfolio", keep_ids, workers)
