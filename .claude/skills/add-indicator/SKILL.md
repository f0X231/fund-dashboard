---
name: add-indicator
description: Add or change a technical indicator end to end (scraper/indicators.py, tests, the browser port in web/src/lib/indicators.ts with its Python fixture, web chart toggle, docs). Use when the user asks for a new indicator such as SMA, ROC, a volatility measure or a new streak.
argument-hint: "<indicator name and parameters>"
---

# Add or change an indicator

Indicator: `$ARGUMENTS`

1. **Formula.** State the exact formula and parameters before coding. Funds have only a daily close
   (NAV): no high, low or volume. If the indicator needs high/low, say so and propose a close-only
   variant (as the pseudo-Stochastic does).
2. **Implement** a pure function in `scraper/indicators.py` that takes a `pd.Series` and returns a
   `Series` or `DataFrame` with the same index. Add its columns in `add_indicators()`.
   Leave existing indicators unchanged unless the change was requested.
3. **Test** in `tests/test_indicators.py` against a hand-computed reference on a short series, plus
   edge cases (flat prices, very short series, NaN at the start). Run `.venv/bin/python -m pytest -q`.
4. **Port to the browser**: indicators are not shipped in `nav/{id}.json`; the web computes them in
   `web/src/lib/indicators.ts`. Port the same pandas algorithm there (not just the textbook formula:
   ewm `adjust=False` NaN handling, rolling `min_periods=1`, ddof), add the key to `INDICATOR_KEYS`
   and to `KEYS` in `scripts/make_indicator_fixture.py`, regenerate the fixture with
   `.venv/bin/python -m scripts.make_indicator_fixture`, and run `npm test` in `web/` (every row
   must match Python within 1e-9). If the screener needs its latest value, add it to the snapshot
   in `build_site_data.nav_payload`.
5. **Web**: add it to the FundDetail indicator toggles (overlay on the NAV pane if it is in price
   units, otherwise its own pane) in `web/src/pages/navChart.ts`.
6. **Docs**: update the indicator list in `README.md` (Thai) and `docs/data-schema.md`.
7. Summarise in Thai what changed and the size impact. Do not commit without asking.
