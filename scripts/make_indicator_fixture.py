"""Write the Python reference values that web/src/lib/indicators.test.ts compares against.

The browser computes indicators from `v` in nav/{fund_id}.json, which build_site_data rounds to
4 decimals. To compare formulas (not rounding), the reference is computed here from exactly that
rounded `v`, using scraper.indicators.add_indicators (the source of truth, matching the notebook).

    .venv/bin/python -m scripts.make_indicator_fixture                # default funds below
    .venv/bin/python -m scripts.make_indicator_fixture F0000ABCDE ... # other funds

Re-run after changing a formula in scraper/indicators.py, then run `npm test` in web/.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pandas as pd

from scraper import config, storage
from scraper.build_site_data import nav_payload
from scraper.fetch_nav import nav_path
from scraper.indicators import add_indicators

OUT = config.ROOT / "web" / "src" / "lib" / "__fixtures__" / "indicators.json"

# short fund with many flat days, long fund, fund with a 745-day gap in its NAV dates
DEFAULT_FUNDS = {
    "F00002KM1P": "short (30 rows, mostly flat)",
    "F00000X1H8": "long (2,596 rows)",
    "F000014FVD": "gap (1,214 rows, 745-day gap)",
}

KEYS = [
    "EMA20", "EMA50", "EMA90", "EMA200",
    "Bollinger_Upper", "Bollinger_Mid", "Bollinger_Lower",
    "MACD", "MACD_Signal", "MACD_Histogram",
    "RSI14", "RSI_Signal", "%K", "%D",
]


def _clean(x: float) -> float | None:
    x = float(x)
    return x if math.isfinite(x) else None


def reference(v: list) -> dict[str, list]:
    values = pd.Series([math.nan if x is None else float(x) for x in v], dtype="float64")
    ind = add_indicators(pd.DataFrame({"value": values}))
    return {k: [_clean(x) for x in ind[k]] for k in KEYS}


def synthetic() -> list:
    """Edge cases no real fund covers together: nulls (at the start and inside), flat runs, a drop."""
    return [None, 10.0, 10.0, 10.0, 10.0, 10.5, None, 10.25, 10.25, 9.75, 10.0, 10.0, 10.0, 10.0, 10.0,
            10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.1, None, None, 10.3, 9.9, 9.9, 10.05, 10.2]


def main(argv: list[str]) -> int:
    funds = {fid: "" for fid in argv} if argv else DEFAULT_FUNDS
    cases = []
    for fid, label in funds.items():
        payload, _ = nav_payload(storage.read_nav(nav_path(fid)))
        cases.append({"name": fid, "label": label, "v": payload["v"], "expected": reference(payload["v"])})
    v = synthetic()
    cases.append({"name": "synthetic", "label": "nulls and flat runs", "v": v, "expected": reference(v)})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    # one case per line keeps diffs readable; floats use repr, so they round-trip exactly
    text = "{\"cases\": [\n" + ",\n".join(json.dumps(c, ensure_ascii=False, separators=(",", ":")) for c in cases) + "\n]}\n"
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(config.ROOT)}: " + ", ".join(f"{c['name']} ({len(c['v'])})" for c in cases))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
