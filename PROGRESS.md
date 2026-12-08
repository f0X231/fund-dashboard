# Progress

## Status

| Part | State |
|---|---|
| Scraper (`scraper/`) | Done: client, fetchers, incremental NAV, indicators, clean, build_site_data, legacy import |
| Tests (`tests/`) | Done: 64 tests for clean, indicators, NAV merge, client retries |
| Data workflows | Done: `daily-update.yml`, `weekly-update.yml`, `tests.yml` (not yet run on GitHub) |
| Seed data | Legacy notebook export (Aug 2025) + 5 freshly fetched funds |
| Web (`web/`) | Not started: Vite + React + TS, pages Screener / FundDetail / MarketOverview |
| Deploy (`deploy-pages.yml`) | Not started |
| Claude Code setup (`.claude/`, `CLAUDE.md`, `docs/`) | Installed, not committed yet |

## Next steps

1. Scaffold `web/` (Vite + React + TS + ECharts) and build the three pages against the JSON in
   `web/public/data/` (`python3 -m scraper.run build` to generate it locally). Show the data date from
   `last_run.json` on every page.
2. Add `.github/workflows/deploy-pages.yml`: run `scraper.build_site_data`, `npm ci && npm run build`,
   upload and deploy to Pages; triggered by push to `main` (web/**) and by the data workflows.
3. Push `develop`, enable Actions write permission and Pages, then run `weekly-update` and
   `daily-update` manually with `limit` first, then a full run; check `last_run.json` errors.

## Open decisions

- Repo size: NAV for all ~3,600 funds is ~300 MB, and `performance.jsonl` (~8 MB) changes almost
  every line daily. Options: drop `amount` from NAV CSVs, or stop committing `performance.jsonl`
  and rebuild it at deploy time.
- Site size: per-fund JSON is 50–95 KB with NAV (~170 MB total). Tunable via
  `FD_SITE_INDICATOR_ROWS` (default 500).
- Delete the legacy files `data/raw/*.csv` and `data/nav/*_nav.csv` (gitignored, already imported)?

## Log

- 2026-12-08: Scraper, tests, daily/weekly workflows and Thai README committed on `develop`
  (`30d8b37`). Verified against 5 live funds and against the notebook's NAV indicator output.
- 2026-12-08: Installed Claude Code project setup: `CLAUDE.md`, `PROGRESS.md`,
  `CLAUDE.local.md.example`, `docs/` (architecture, data schema, Finnomena API), `.claude/settings.json`
  (permissions + hooks), hooks `guard_bash.py` / `guard_files.py` / `session_context.py`, path-scoped
  rules for scraper, data, web, workflows and tests, agents `data-auditor` and `web-reviewer`, skills
  `update-data`, `add-indicator`, `pre-push-check`. Written from the spec because the source folder
  `claude-setup/repo/` was not found.
- 2026-12-08: Data workflows now commit `last_run.json` even when the whole fetch fails
  (`continue-on-error` on the fetch step, `FORCE_META=1` in `commit-data.sh`), then fail the job so
  the failure is visible. Note: scheduled workflows only run on the default branch (`main`), so the
  cron starts after `develop` is merged into `main`.
