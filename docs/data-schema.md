# Data schema

## `data/raw/*.jsonl` (committed, generated)

One JSON object per line, `sort_keys`, `ensure_ascii=False`, sorted by `fund_id`. Each line is the
API's `data` payload unchanged, plus `fund_id`.

| File | Source endpoint | Refreshed by |
|---|---|---|
| `fund_list.jsonl` | `public/list/` (`id` renamed to `fund_id`) | weekly |
| `overview.jsonl` | `v2/public/funds/{id}` | weekly |
| `fees.jsonl` | `v2/public/funds/{id}/fee` | weekly |
| `portfolio.jsonl` | `v2/public/funds/{id}/portfolio` | weekly |
| `performance.jsonl` | `v2/public/funds/{id}/performance` | daily |

Important fields: `overview.sec_is_active` (False = closed, filtered out), `overview.fund_tax_type`
/ `tax_saving_fund`, `overview.risk_level`, `performance.data_date` (latest NAV date known to the
API), `performance.net_assets` (0 means unknown), `performance.returns_year`, `total_return_*`,
`total_return_avg_*` (peer-group average).

Portfolio sections are `{data_date, elements: [{name, percent, ...}]}`. `regional_exposure` mixes
regions with market types (`Emerging Market`, `Developed Country`), so it sums to 200%;
`clean.split_region_market()` separates them.

## `data/nav/{fund_id}.csv` (committed, generated)

```
date,value,amount
2010-02-09,9.9996,56168713
```

Sorted by date, unique dates, floats written with `%.10g`. Indicators are not stored.

## `data/meta/last_run.json` (committed, generated)

```json
{
  "updated_at": "2026-12-08T20:00:05+00:00",
  "data_date": "2026-12-04",
  "fund_count": 3653,
  "active_fund_count": 3322,
  "resume": {
    "daily":  {"cycle_started_at": "2026-12-08T15:00:03+00:00", "next_fund_id": "F00000ABCD",
               "done": 2050, "total": 3322, "completed_at": null, "last_stop_reason": "time_budget"},
    "weekly": {"cycle_started_at": "...", "next_fund_id": null, "done": 3653, "total": 3653,
               "completed_at": "2026-12-06T04:12:00+00:00", "last_stop_reason": null}
  },
  "jobs": {
    "daily": {"started_at": "...", "finished_at": "...", "duration_sec": 17990, "mode": "cycle",
              "funds_planned": 3322, "funds_processed": 2050,
              "stopped_reason": "time_budget" | "rate_limited" | null, "stop_message": "...",
              "steps": {"performance": {"ok": 2050, "failed": 0, "stored": 3347},
                        "nav": {"ok": 2049, "failed": 1, "updated": 1900, "up_to_date": 149, "new_rows": 1900}},
              "stats": {"requests": 4120, "http_429": 0, "http_5xx": 2, "network_errors": 1,
                        "retries": 3, "long_pauses": 82, "sleep_sec": 16210},
              "error_count": 1, "errors": [{"step": "nav", "fund_id": "F...", "error": "..."}]},
    "weekly": {"...": "..."}
  }
}
```

- `resume.<job>` is the cursor for a cycle split across runs: the next run starts at `next_fund_id`.
  `scripts/commit-data.sh` commits the file whenever `resume` changes.
- `mode: "test"` marks `--limit` / `--funds` runs, which never change `resume`.

## `web/public/data/` (built at deploy, gitignored)

| File | Shape |
|---|---|
| `meta.json` | `{updated_at, data_date, fund_count, funds_with_nav, source, source_url}` from `last_run.json` (shown on every page) |
| `funds.json` | `{columns: [...], rows: [[fund_id, ...], ...]}`; columns listed in `build_site_data.SCREENER_COLUMNS`, active funds only; `has_nav` tells whether `nav/{id}.json` exists |
| `filters.json` | `{broad_categories, categories, amcs, risk_levels, tax_types}` |
| `market.json` | `{total, by_broad_category, by_category, by_amc, by_risk, by_tax_type}`; each item `{key, count, net_assets, median_return_1y/3y/5y}` |
| `funds/{fund_id}.json` | detail fields, `performance{period: {fund, category_avg}}`, `risk{period: {std, sharpe, max_drawdown}}`, `returns_year[{year, fund, category_avg}]`, `portfolio{asset, sector, region, market, top_holdings: {date, items: [[name, pct]]}}`, `has_nav`, `snapshot` |
| `nav/{fund_id}.json` | `{fund_id, t0, dt, v}`; only for funds with a NAV file; loaded lazily by the detail and compare pages |

`nav/{fund_id}.json` encoding: `t0` = first date, `dt[i]` = days since previous row (`dt[0] = 0`), `v` = NAV values
rounded to 4 decimals (full history). Missing values are `null`.

Indicators are not stored in the file. The browser computes them from `v` over the full history
(`web/src/lib/indicators.ts`: EMA20/50/90/200, Bollinger_Upper/Mid/Lower, MACD, MACD_Signal,
MACD_Histogram, RSI14, RSI_Signal, %K, %D). That code ports the pandas algorithms used by
`scraper/indicators.py`, which stays the source of truth; `web/src/lib/indicators.test.ts` checks every
indicator and row against Python output in `web/src/lib/__fixtures__/indicators.json` (|diff| ≤ 1e-9),
regenerated with `.venv/bin/python -m scripts.make_indicator_fixture`. The screener's `rsi14` and
streak columns (`funds.json`, `snapshot`) are still computed in Python at build time.
