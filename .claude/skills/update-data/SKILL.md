---
name: update-data
description: Run the fund-dashboard scraper locally in a safe, limited way and verify the result. Use when the user asks to refresh, fetch or test-scrape fund data, or to check that a scraper change works against the live API.
argument-hint: "[daily|weekly|all] [--limit N | --funds F1,F2]"
allowed-tools: Bash(.venv/bin/python -m scraper.run *) Bash(.venv/bin/python -m pytest *) Bash(git status *) Bash(git diff *) Read
---

# Update data (limited live run)

Arguments: `$ARGUMENTS` (job and size; default `daily --limit 5`).

1. Make sure the venv exists; if not: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
2. Run tests first: `.venv/bin/python -m pytest -q`. Stop if they fail.
3. Run the job with a limit. Never do a full run unless the user explicitly asked for one:
   `.venv/bin/python -m scraper.run <job> --limit <N>` or `--funds F1,F2`.
   A full cycle is 6,600 (daily) to 10,300 (weekly) requests and takes 8–12 hours at the polite
   rate; it belongs in GitHub Actions, which split it across runs.
4. Read `data/meta/last_run.json` and report: steps (ok/failed), `error_count`, top errors,
   `data_date`, request count and duration.
5. Run it again with the same arguments and confirm that nothing in `data/` changed except
   `data/meta/last_run.json` (`git status --short data`). If something changed, the output is not
   deterministic: investigate.
6. If the user wants site data too: `.venv/bin/python -m scraper.run build`.
7. Summarise in Thai. Do not commit; ask first.
