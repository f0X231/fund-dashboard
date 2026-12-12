# fund-dashboard

Thai mutual fund dashboard. A Python scraper pulls public data from Finnomena's API on a schedule
(GitHub Actions) and commits it to `data/`. A static Vite + React + TypeScript site in `web/` is
built from that data and deployed to GitHub Pages.

- Repo: https://github.com/f0X231/fund-dashboard
- Site: https://f0x231.github.io/fund-dashboard/ (deployed by `deploy-pages.yml` once Pages is enabled)
- Current status and next steps: @PROGRESS.md
- Architecture and data formats: @docs/architecture.md, @docs/data-schema.md
- Finnomena endpoints: @docs/finnomena-api.md

## Language

- Talk to the user in Thai.
- Write code, comments in new files, commit messages and docs in English.
  UI strings and investment disclaimers on the site are Thai.
- `README.md` and some existing scraper docstrings are Thai; keep them Thai when editing them.

## Layout

```
scraper/        Python package (client, fetch_*, indicators, clean, build_site_data, run)
data/raw/       API payloads as JSONL, one fund per line, sorted by fund_id   (generated)
data/nav/       {fund_id}.csv with date,value,amount                          (generated)
data/meta/      last_run.json: run times, data_date, counts, errors           (generated)
web/            Vite + React + TS; web/public/data/ is built at deploy time  (gitignored)
tests/          pytest
notebooks/      original notebook, reference only; do not import from it
docs/           architecture, data schema, API notes
.github/workflows/  daily-update, weekly-update, tests (pytest + web), deploy-pages
```

## Commands

Local Python is `python3` (3.15 on this machine; CI uses 3.12). Use the venv in `.venv/`.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q                       # all tests, < 1 s, no network
.venv/bin/python -m scraper.run daily --limit 5     # live fetch, 5 funds only
.venv/bin/python -m scraper.run weekly --limit 5
.venv/bin/python -m scraper.run build               # writes web/public/data/
.venv/bin/python -m scraper.import_legacy           # one-off seed from notebook CSVs
```

Web: `cd web && npm ci && npm run dev | test | lint | build` (run `scraper.run build` first for data).

## Rules that matter

- **Never hand-edit generated data** (`data/raw`, `data/nav`, `data/meta`, `web/public/data`).
  Change the scraper and re-run it. A hook blocks these edits.
- **Be gentle with the API.** All requests go through `FinnomenaClient` (shared rate limiter, retries).
  Do not add bare `requests.get` calls. Use `--limit` or `--funds` when testing live; never run a full
  fetch (~7,000+ requests) locally unless the user asks.
- **One fund failing must not fail the job.** Record it in the errors list that ends up in
  `last_run.json`, keep the fund's previous data, and continue.
- **Deterministic output.** Files in `data/` must be byte-identical when the data has not changed,
  so the workflows can skip empty commits. Sort records, fix float formatting, no timestamps in data
  files (only in `last_run.json`).
- **Indicators must match the notebook** (`notebooks/finnomena.ipynb`, latest version). If you
  change a formula, update `tests/test_indicators.py` and say why.
- Tests must not hit the network. Use fakes like those in `tests/test_fetch.py`.
- Do not commit, push or open PRs without asking. Never force-push. Work on `develop`; PRs go to `main`.

## Git rule
ห้ามรัน git commit, git push, git merge, gh pr create เด็ดขาด ให้แก้ไฟล์แล้วแสดง git diff ให้ฉันตรวจ ฉันจะ commit เอง
