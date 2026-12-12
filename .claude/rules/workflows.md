---
paths:
  - ".github/workflows/**/*.yml"
  - "scripts/**"
---

# GitHub Actions rules

- Data workflows share `concurrency: group: data-update` and commit via `scripts/commit-data.sh`
  (skips the commit when only `last_run.json` changed; on a rejected push it rebuilds the commit on the
  remote and merges `last_run.json` with `scraper.merge_meta`, never `git rebase`). Keep these properties.
- Pushes made with `GITHUB_TOKEN` do not trigger other workflows. `deploy-pages.yml` therefore
  listens to `workflow_run` of daily-update / weekly-update (success or failure, since a stopped run
  still commits partial data). Do not also add `gh workflow run` steps: that deploys twice.
  `workflow_run` only fires on the default branch (`main`).
- Cron is UTC. Asia/Bangkok is UTC+7. Write the Thai local time in a comment next to each cron.
- Use a block scalar (`run: |`) for `run:` lines that contain `": "`; validate YAML after editing:
  `.venv/bin/python -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]))" <file>`.
- Pin actions to a major version (`actions/checkout@v4`). Python 3.12 in CI.
