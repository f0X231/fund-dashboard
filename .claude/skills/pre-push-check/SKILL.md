---
name: pre-push-check
description: Checklist to run before proposing a commit, push or PR in fund-dashboard. Runs tests, lint and YAML validation, and checks that no generated or secret files are staged. Use when the user says they want to commit, push or open a PR.
allowed-tools: Bash(.venv/bin/python *) Bash(git status *) Bash(git diff *) Bash(git log *) Bash(npm run *) Read Grep Glob
---

# Pre-push check

Run each step and report pass/fail in a table. Do not commit or push; the user decides.

1. `git status --short` and `git diff --cached --stat`: list what would be committed.
2. Nothing secret or unintended is staged: no `.env*`, `CLAUDE.local.md`, `.claude/settings.local.json`,
   `.venv/`, `node_modules/`, `web/dist/`, `web/public/data/`, legacy `data/raw/*.csv` or
   `data/nav/*_nav.csv`.
3. If `data/` is staged in a commit that is not a data update, ask whether that is intended.
4. `.venv/bin/python -m pytest -q`
5. Every `.github/workflows/*.yml` parses:
   `.venv/bin/python -c "import yaml,glob;[yaml.safe_load(open(f)) for f in glob.glob('.github/workflows/*.yml')]"`
   (install `pyyaml` into the venv if missing).
6. `.claude/settings.json` parses as JSON.
7. If `web/package.json` exists and `web/node_modules` is installed: `npm run lint` and `npm run build` in `web/`.
8. Branch is `develop` or a feature branch, not `main`. Show `git log --oneline origin/main..HEAD`
   if the remote branch exists.
9. Propose a conventional commit message (`feat:`, `fix:`, `chore:`, `data:`, `docs:`) in English,
   ending with the attribution line required by the session, and ask the user to confirm.
