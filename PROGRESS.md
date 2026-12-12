# Progress

## Status

| Part | State |
|---|---|
| Scraper (`scraper/`) | Done: client, fetchers, incremental NAV, indicators, clean, build_site_data, legacy import |
| Tests (`tests/`) | Done: 105 pytest (incl. `build_site_data`), 18 Vitest in `web/src` |
| Data workflows | Done: `daily-update.yml`, `weekly-update.yml`, `tests.yml` (+ web job) (not yet run on GitHub) |
| Seed data | Legacy notebook export (Aug 2025) + 5 freshly fetched funds |
| Web (`web/`) | Done: Vite + React + TS + ECharts; fund table, risk/return scatter, fund detail, compare |
| Deploy (`deploy-pages.yml`) | Done, not yet run: push to `main` + `workflow_run` after data updates |
| Claude Code setup (`.claude/`, `CLAUDE.md`, `docs/`) | Installed, not committed yet |

## Next steps

1. Merge the `develop` → `main` PR. Then in repo settings: Actions → Workflow permissions →
   *Read and write*; Pages → Source → *GitHub Actions*. Run `deploy-pages` once by hand.
2. Run `weekly-update` and `daily-update` manually with `limit` first, then a full run; check
   `last_run.json` errors and that `deploy-pages` follows each run (`workflow_run`).
3. Check the live site on a phone; watch site size once NAV covers all funds (see below).
4. Possible later work: market overview page from `market.json` (built but not used yet), tax-type filter.

## Open decisions

- Repo size: NAV for all ~3,600 funds is ~300 MB, and `performance.jsonl` (~8 MB) changes almost
  every line daily. Options: drop `amount` from NAV CSVs, or stop committing `performance.jsonl`
  and rebuild it at deploy time.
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
- 2026-12-08: Web dashboard in `web/` (React 19, Vite 8, ECharts 6, hash routing, base `/fund-dashboard/`,
  chart pages lazy-loaded) and `deploy-pages.yml`. `build_site_data` now writes `meta.json` and
  separate `nav/{id}.json`; detail files carry `has_nav`. Data workflows no longer call
  `gh workflow run` (deploy listens to `workflow_run`), rule `workflows.md` updated. Checked in
  headless Chrome at desktop and 390 px widths with 35 local funds.
- 2026-12-12: Fixed failed "Commit if data changed" steps (daily 2026-12-10 and 2026-12-11). Cause: a
  run queued behind another in the `data-update` concurrency group checks out `github.sha` from when it
  was triggered, so it started from an old commit and its push was rejected; the `git pull --rebase`
  retry then conflicted on last_run.json and the whole run's data was lost. Data workflows now check
  out `ref: github.ref_name` (latest branch at job start). As a fallback, `commit-data.sh` no longer
  rebases: it rebuilds the commit on the latest remote (this job's changed data files win, other files
  come from the remote) and 3-way merges last_run.json per key with `scraper.merge_meta`.
- 2026-12-12: Decision: chart indicators are computed in the browser instead of at build time.
  Measured on `origin/main` data (2,948 active funds): `nav/*.json` was 189 MB (66 MB gzip), 72% of it
  the 500-row `ind` arrays. `nav_payload` now writes only `{fund_id, t0, dt, v}` (full history) and
  `FD_SITE_INDICATOR_ROWS` is gone. `web/src/lib/indicators.ts` ports the pandas algorithms of
  `scraper/indicators.py` (still the source of truth); Vitest compares every indicator and row with
  Python output for 3 real funds (short/flat, long, 745-day gap) + a synthetic null case
  (`scripts/make_indicator_fixture.py`, |diff| ≤ 1e-9; a one-off sweep of 400 funds gave max 2.4e-11).
  Charts now have indicators for every range, warmed up from the first NAV. Rejected: trimming NAV
  history to N years (loses data for little gain) and integer-delta NAV encoding (small gzip gain).
