"""3-way merge of data/meta/last_run.json, used by scripts/commit-data.sh when a push is rejected.

Two data jobs can finish close together (for example a manual weekly run while the scheduled daily
run pushes). Both rewrite last_run.json, so a plain git rebase conflicts. Each job only changes its
own entries (jobs.<job>, resume.<job>) plus a few summary fields, so a key-by-key merge is safe:

- key unchanged on our side   -> take theirs (the remote)
- key unchanged on their side -> take ours
- changed on both: dicts are merged recursively; updated_at / data_date take the later value;
  anything else takes ours (our run is the one being committed now).

Usage: python3 -m scraper.merge_meta BASE OURS THEIRS OUT   (missing/invalid files count as {})
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_MISSING = object()
_LATEST_WINS = {"updated_at", "data_date"}


def merge(base: Any, ours: Any, theirs: Any, key: str | None = None) -> Any:
    if ours == base:
        return theirs
    if theirs == base or ours == theirs:
        return ours
    if isinstance(ours, dict) and isinstance(theirs, dict):
        base_d = base if isinstance(base, dict) else {}
        out: dict = {}
        for k in list(theirs) + [k for k in ours if k not in theirs]:
            value = merge(base_d.get(k, _MISSING), ours.get(k, _MISSING), theirs.get(k, _MISSING), k)
            if value is not _MISSING:
                out[k] = value
        return out
    if key in _LATEST_WINS and isinstance(ours, str) and isinstance(theirs, str):
        return max(ours, theirs)
    return ours


def _load(path: str) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    base, ours, theirs, out = argv
    merged = merge(_load(base), _load(ours), _load(theirs))
    Path(out).write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
