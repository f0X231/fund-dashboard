---
paths:
  - "tests/**/*.py"
---

# Test rules

- No network in tests. Use fakes (`FakeSession`, `FakeClient` in `tests/test_fetch.py`) and `tmp_path`.
- Test behaviour that matters for this project: null handling, region/market split, incremental NAV
  merge, determinism (writing twice changes nothing), retry/429 handling, indicator formulas.
- Indicator tests compare against a hand-computed reference, not against the implementation itself.
- Keep the suite under a few seconds: `.venv/bin/python -m pytest -q`.
