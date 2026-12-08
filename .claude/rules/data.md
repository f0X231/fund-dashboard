---
paths:
  - "data/**"
  - "web/public/data/**"
---

# Generated data

- Files under `data/raw`, `data/nav`, `data/meta` and `web/public/data` are generated. Do not edit
  them by hand (a hook blocks it). Fix the producer in `scraper/` and re-run.
- Formats are documented in `docs/data-schema.md`. If you change a format, update that doc, the
  web types that read it, and `build_site_data.py` together.
- `data/raw/*.csv` and `data/nav/*_nav.csv` are legacy notebook exports, gitignored, already imported.
- To inspect data, read only what you need (pandas or `head`); the files are large.
