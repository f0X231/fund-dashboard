# Finnomena public API (as used here)

Base: `https://www.finnomena.com/fn3/api/fund`. Unofficial and undocumented: shapes can change
without notice. Be polite: one request at a time with a random 1.5–4 s gap and a 30–90 s pause every
50 requests (see `scraper/client.py`).

| Endpoint | Returns |
|---|---|
| `public/list/` | bare JSON list: `{id, short_code, name_th, aimc_category_id, is_nter_pick}` (~3,650 funds) |
| `v2/public/funds/{id}` | overview |
| `v2/public/funds/{id}/performance` | returns, std, sharpe, drawdown, peer averages, `returns_year`, `net_assets`, `data_date` |
| `v2/public/funds/{id}/portfolio` | `top_holdings`, `asset_allocation`, `global_stock_sector`, `regional_exposure` |
| `v2/public/funds/{id}/fee` | `fees[{description, rate, actual_value, unit, ...}]` |
| `v2/public/funds/{id}/nav/q?range=R` | `{fund_id, short_code, navs[{date, value, amount, ...}]}` |

v2 responses are wrapped: `{"status": true, "service_code": "51", "data": {...}}`. Errors return
`status: false` with `error_message` (e.g. HTTP 404 for an unknown fund id).

NAV `range` values verified 2026-12-08: `1W`, `1M`, `3M`, `1Y`, `MAX` work; `5D` returns 422.
Others (`6M`, `3Y`, `5Y`) were not checked.

Fee `description` values seen: `ค่าธรรมเนียมการขายหน่วยลงทุน (Front-end Fee)`,
`ค่าธรรมเนียมการรับซื้อคืนหน่วยลงทุน (Back-end Fee)`, `ค่าธรรมเนียมการจัดการ`,
`ค่าธรรมเนียมและค่าใช้จ่ายรวมทั้งหมด`, `... (SWITCHING IN)`, `... (SWITCHING OUT)`,
`ค่าธรรมเนียมการโอนหน่วยลงทุน` (unit may be บาท; skipped).

NAV is usually published the evening of the trading day; some funds publish a day or more later,
which the incremental logic picks up on the next run.
