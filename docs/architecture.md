# Architecture

```
Finnomena API ──(GitHub Actions: daily / weekly)──> scraper ──> data/ (committed)
                                                                  │
                                       deploy-pages: build_site_data
                                                                  ▼
                                          web/public/data/*.json ──> Vite build ──> GitHub Pages
```

## Jobs

| Job | Schedule | Steps |
|---|---|---|
| `scraper.run weekly` | Sun 03:00 Asia/Bangkok | fund list → overview (all listed) → fee + portfolio (active only) |
| `scraper.run daily` | Mon–Fri 22:00 Asia/Bangkok | performance (active) → NAV incremental (active) |
| `scraper.run build` | in deploy | raw + NAV → compact JSON for the site |

Both data workflows share the concurrency group `data-update`, then run `scripts/commit-data.sh`,
which commits only if something other than `data/meta/last_run.json` changed (or the resume cursor
moved). Pushes made with `GITHUB_TOKEN` do not trigger other workflows, so `deploy-pages.yml` listens
to `workflow_run` of both data workflows (conclusion success or failure) as well as to pushes to `main`.

## Deploy (`deploy-pages.yml`)

`python -m scraper.run build` → `web/public/data/` → `npm ci && npm test && npm run build` (Vite copies
`public/` into `dist/`) → `actions/upload-pages-artifact` → `actions/deploy-pages`. Pages source must
be set to "GitHub Actions". The built JSON is never committed.

## Web (`web/`)

Vite + React + TypeScript, ECharts (modular imports, chart pages lazy-loaded). Hash routing so Pages
needs no rewrites; Vite `base` is `/fund-dashboard/`.

| Route | Page | Data loaded |
|---|---|---|
| `#/` | fund table: search, filters (broad category, AIMC category, AMC, risk), sort, compare checkboxes | `meta.json`, `funds.json` |
| `#/risk` | risk vs return scatter (1y/3y/5y), click opens the fund | `funds.json` |
| `#/fund/{id}` | detail, returns vs peer average, yearly returns, portfolio, NAV chart with EMA/Bollinger toggles and MACD/RSI/Stochastic panels | `funds/{id}.json`, `nav/{id}.json` |
| `#/compare?ids=A,B` | 2–4 funds, cumulative return from a common start date | `funds.json`, `nav/{id}.json` per fund |

Every page shows the data date from `meta.json` and the Thai disclaimer (in `components/Layout.tsx`).
The compare selection is kept in `localStorage`.

## Scraper modules

| Module | Responsibility |
|---|---|
| `config.py` | Paths and tunables (`FD_*` env vars) |
| `client.py` | `FinnomenaClient`: one session, strictly sequential; `Throttle` adds a random 1.5–4 s gap and a 30–90 s pause every 50 requests and enforces the time budget; retries 429/5xx/timeouts up to 5 times with exponential backoff + jitter or `Retry-After`; raises `RateLimitedError` after 3 consecutive 429s and `BudgetExceeded` at the deadline; no retry on other 4xx; unwraps `{status, data}` |
| `cycle.py` | resume state: plan which funds to process this run and advance the cursor (`last_run.json → resume.<job>`) |
| `storage.py` | Deterministic JSONL/CSV/JSON writers, write only when content changed, `merge_records()` keeps old data for failed funds |
| `fetch_funds.py` | fund list, overview, fee, performance → `data/raw/*.jsonl` |
| `fetch_portfolio.py` | portfolio → `data/raw/portfolio.jsonl` |
| `fetch_nav.py` | incremental NAV: skip if `performance.data_date` ≤ last date in file, otherwise smallest range covering the gap, append only missing dates |
| `indicators.py` | EMA 20/50/90/200, MACD 12/26/9, RSI 14 (Wilder) + EMA5 signal, pseudo-Stochastic 14/3, Bollinger 20/2, streaks |
| `clean.py` | parse/explode portfolio JSON, split region vs market, active filter, null handling, fee parsing, fund table |
| `build_site_data.py` | writes `meta.json`, `funds.json`, `filters.json`, `market.json`, `funds/{id}.json`, `nav/{id}.json` (NAV only; the web computes chart indicators in `web/src/lib/indicators.ts`) |
| `run.py` | CLI, writes `last_run.json`, exit 2 only if the main step failed completely |
| `import_legacy.py` | one-off conversion of the notebook's CSV exports |

## Failure model

- A fund that fails is skipped, logged in `last_run.json → jobs.<job>.errors` (capped at 300, with
  `error_count`), and its previous record is kept.
- If the fund list cannot be fetched, the stored list is used.
- The job exits 2 (workflow goes red, nothing committed) only when every request in the main step failed.
