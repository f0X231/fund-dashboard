#!/usr/bin/env python3
"""PreToolUse hook for Bash: block dangerous commands.

Reads the hook JSON from stdin. Exit 2 blocks the command and sends stderr to Claude.
Exit 0 lets it through (normal permission rules still apply).
"""

from __future__ import annotations

import json
import re
import shlex
import sys

RULES: list[tuple[str, str]] = [
    # git history rewriting / force pushes
    (r"\bgit\s+push\b[^;&|]*\s(--force(-with-lease)?(=\S+)?|-f\b|-[a-zA-Z]*f[a-zA-Z]*\b|\+\S+)",
     "Force-push is not allowed. Push normally, or ask the user to do it themselves."),
    (r"\bgit\s+push\b[^;&|]*\b(origin\s+)?(main|master)\b(?!-)",
     "Do not push directly to main. Push develop or a feature branch and open a PR (ask the user first)."),
    (r"\bgit\s+reset\s+--hard\b", "git reset --hard discards work. Ask the user first."),
    (r"\bgit\s+clean\s+-[a-zA-Z]*f", "git clean -f deletes untracked files (including legacy data). Ask the user first."),
    (r"\bgit\s+(filter-branch|filter-repo)\b", "Rewriting history is not allowed."),
    (r"\bgit\s+branch\s+-D\b", "Force-deleting branches is not allowed without asking."),
    # destructive deletes
    (r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*\s+(-[a-zA-Z]+\s+)*(/|~|\$HOME|\.|\*|data|notebooks|\.git)(/?\s|/?$|/\*)",
     "Recursive delete of the repo, data/, notebooks/ or .git is blocked. Delete specific files instead, after asking."),
    # full live scrape without limit is fine to ask about, but never with tiny intervals
    (r"FINNOMENA_(MIN|MAX)_DELAY=['\"]?(0*\.\d*|0+)(['\"\s]|$)",
     "Do not set FINNOMENA_MIN_DELAY/MAX_DELAY below 1 s: it hammers the Finnomena API."),
    # secrets: a reader command whose argument is a .env file (not a redirect target)
    (r"(^|[;&|]\s*)(cat|less|more|head|tail|bat)\s+([^;&|<>]*\s)?(\S*/)?\.env(\.[\w.-]+)?(\s|$|[;&|])",
     "Do not print .env files."),
]

HEREDOC_START = re.compile(r"<<-?\s*(['\"]?)(\w+)\1")


def strip_heredocs(command: str) -> str:
    """Drop heredoc bodies: their text is data, not commands."""
    out: list[str] = []
    terminator: str | None = None
    for line in command.splitlines():
        if terminator is not None:
            if line.strip() == terminator:
                terminator = None
            continue
        out.append(line)
        m = HEREDOC_START.search(line)
        if m:
            terminator = m.group(2)
    return "\n".join(out)


def check(command: str) -> str | None:
    for line in strip_heredocs(command).splitlines():
        normalized = " ".join(line.split())
        for pattern, reason in RULES:
            if re.search(pattern, normalized):
                return reason
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0  # never break the session on malformed input
    if payload.get("tool_name") != "Bash":
        return 0
    command = str((payload.get("tool_input") or {}).get("command") or "")
    reason = check(command)
    if reason:
        try:
            shown = " ".join(shlex.split(command))[:200]
        except ValueError:
            shown = command[:200]
        print(f"Blocked by .claude/hooks/guard_bash.py: {reason}\nCommand: {shown}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
