---
paths:
  - "scraper/**/*.py"
---

# Scraper rules

- Every HTTP call goes through `FinnomenaClient` (`scraper/client.py`). No bare `requests` calls.
- Per-fund work goes through `fetch_all()` so failures are collected, not raised.
- New tunables go in `scraper/config.py` as `FD_*` env vars with safe defaults; document them in README.
- Write data only through `scraper/storage.py` (`write_jsonl`, `write_nav`, `write_json`) so output
  stays deterministic and unchanged files are not rewritten.
- Keep raw files raw: store the API's `data` payload as-is; cleaning happens in `clean.py`.
- Python 3.12 compatible (CI). Type hints, `from __future__ import annotations`, no new heavy deps
  without asking (current deps: pandas, numpy, requests).
- After changing scraper code, run `.venv/bin/python -m pytest -q`; for fetch logic also run a live
  check with `--limit 3`.
