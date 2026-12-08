"""พอร์ต (top holdings, สัดส่วนสินทรัพย์, อุตสาหกรรม, ภูมิภาค) -> data/raw/portfolio.jsonl

ดึงผ่าน FinnomenaClient.fund_portfolio() ทีละกองใน scraper/run.py และเขียนด้วย fetch_funds.store()
"""

from __future__ import annotations

from . import config

PORTFOLIO_FILE = config.RAW_DIR / "portfolio.jsonl"
