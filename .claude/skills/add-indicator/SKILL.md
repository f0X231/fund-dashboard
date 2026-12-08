---
name: add-indicator
description: Add or change a technical indicator end to end (scraper/indicators.py, tests, build_site_data, web chart toggle, docs). Use when the user asks for a new indicator such as SMA, ROC, a volatility measure or a new streak.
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
4. **Expose to the site**: add the column and its rounding to `INDICATOR_COLUMNS` in
   `scraper/build_site_data.py`. Mind the size: each column adds about 3.5 KB per fund with the
   default 500 rows. Run `.venv/bin/python -m scraper.run build` and check one `funds/*.json`.
5. **Web**: add it to the FundDetail indicator toggles (overlay on the NAV pane if it is in price
   units, otherwise its own pane) and to the TS types.
6. **Docs**: update the indicator list in `README.md` (Thai) and `docs/data-schema.md`.
7. Summarise in Thai what changed and the size impact. Do not commit without asking.
