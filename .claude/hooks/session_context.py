#!/usr/bin/env python3
"""SessionStart hook: print a short status line that is added to Claude's context.

Shows the current branch, latest data date and error counts from data/meta/last_run.json.
Always exits 0; any problem just produces less output.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    lines = []
    try:
        branch = subprocess.run(
            ["git", "-C", str(root), "branch", "--show-current"],
            capture_output=True, text=True, timeout=5,
        ).stdout.strip()
        if branch:
            lines.append(f"git branch: {branch}")
    except (OSError, subprocess.SubprocessError):
        pass

    last_run = root / "data" / "meta" / "last_run.json"
    try:
        data = json.loads(last_run.read_text(encoding="utf-8"))
        jobs = data.get("jobs") or {}
        summary = ", ".join(
            f"{name}: {job.get('finished_at', '?')} ({job.get('error_count', 0)} errors)"
            for name, job in sorted(jobs.items())
        )
        lines.append(
            f"data_date: {data.get('data_date')}, funds: {data.get('fund_count')} "
            f"(active {data.get('active_fund_count')}); last runs: {summary or 'none'}"
        )
    except (OSError, ValueError):
        lines.append("data/meta/last_run.json: not found (scraper has not run yet)")

    if not (root / ".venv").exists():
        lines.append("No .venv yet: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt")

    if lines:
        print("fund-dashboard status: " + " | ".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
