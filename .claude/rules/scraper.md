---
paths:
  - "scraper/**/*.py"
---

# Scraper rules

- Every HTTP call goes through `FinnomenaClient` (`scraper/client.py`). No bare `requests` calls.
- Requests are strictly sequential: no threads, async or parallel workers. Do not lower the delays
  in `PoliteSettings` or fake a browser User-Agent.
- Per-fund work goes through `JobRun.step()` in `run.py`: `FetchError` is recorded and skipped,
  `StopRun` (rate limited / time budget) ends the run and the cursor in `last_run.json` resumes it.
- New tunables go in `scraper/config.py` as `FD_*` env vars with safe defaults; document them in README.
- Write data only through `scraper/storage.py` (`write_jsonl`, `write_nav`, `write_json`) so output
  stays deterministic and unchanged files are not rewritten.
- Keep raw files raw: store the API's `data` payload as-is; cleaning happens in `clean.py`.
- Python 3.12 compatible (CI). Type hints, `from __future__ import annotations`, no new heavy deps
  without asking (current deps: pandas, numpy, requests).
- After changing scraper code, run `.venv/bin/python -m pytest -q`; for fetch logic also run a live
  check with `--limit 3`.
