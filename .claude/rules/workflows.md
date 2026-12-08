---
paths:
  - ".github/workflows/**/*.yml"
  - "scripts/**"
---

# GitHub Actions rules

- Data workflows share `concurrency: group: data-update` and commit via `scripts/commit-data.sh`
  (skips the commit when only `last_run.json` changed). Keep both properties.
- Pushes made with `GITHUB_TOKEN` do not trigger other workflows; deploy is triggered with
  `gh workflow run deploy-pages.yml` (needs `permissions: actions: write`).
- Cron is UTC. Asia/Bangkok is UTC+7. Write the Thai local time in a comment next to each cron.
- Use a block scalar (`run: |`) for `run:` lines that contain `": "`; validate YAML after editing:
  `.venv/bin/python -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]))" <file>`.
- Pin actions to a major version (`actions/checkout@v4`). Python 3.12 in CI.
