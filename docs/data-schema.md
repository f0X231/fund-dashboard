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
  "updated_at": "2026-12-08T05:25:49+00:00",
  "data_date": "2026-12-04",
  "fund_count": 3653,
  "active_fund_count": 3322,
  "jobs": {
    "daily":  {"started_at": "...", "finished_at": "...", "duration_sec": 4, "requests": 10,
               "steps": {"performance": {"ok": 5, "failed": 0, "stored": 3347},
                         "nav": {"ok": 5, "failed": 0, "updated": 5, "up_to_date": 0,
                                 "no_new_data": 0, "new_rows": 29610, "latest_nav_date": "2026-12-04"}},
               "error_count": 0, "errors": [{"step": "nav", "fund_id": "F...", "error": "..."}]},
    "weekly": {"...": "..."}
  }
}
```

## `web/public/data/` (built at deploy, gitignored)

| File | Shape |
|---|---|
| `last_run.json` | copy of `data/meta/last_run.json` |
| `funds.json` | `{columns: [...], rows: [[fund_id, ...], ...]}`; columns listed in `build_site_data.SCREENER_COLUMNS` |
| `filters.json` | `{broad_categories, categories, amcs, risk_levels, tax_types}` |
| `market.json` | `{total, by_broad_category, by_category, by_amc, by_risk, by_tax_type}`; each item `{key, count, net_assets, median_return_1y/3y/5y}` |
| `funds/{fund_id}.json` | detail fields, `performance{period: {fund, category_avg}}`, `risk{period: {std, sharpe, max_drawdown}}`, `returns_year[{year, fund, category_avg}]`, `portfolio{asset, sector, region, market, top_holdings: {date, items: [[name, pct]]}}`, `nav`, `snapshot` |

`nav` encoding: `t0` = first date, `dt[i]` = days since previous row (`dt[0] = 0`), `v` = NAV values,
`ind_from` = index of the first row that has indicators, `ind{EMA20, EMA50, EMA90, EMA200,
Bollinger_Upper/Mid/Lower, MACD, MACD_Signal, MACD_Histogram, RSI14, RSI_Signal, %K, %D}` arrays
aligned to `v[ind_from:]`. Missing values are `null`.
