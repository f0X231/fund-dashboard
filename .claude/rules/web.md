---
paths:
  - "web/src/**/*.{ts,tsx,css}"
  - "web/*.{ts,json,html}"
---

# Web rules

- Vite + React + TypeScript (strict). Charts with ECharts (or lightweight-charts for NAV).
- Data comes only from static JSON under `import.meta.env.BASE_URL + "data/"`; the site must work
  under the `/fund-dashboard/` base path on GitHub Pages. No runtime calls to Finnomena.
- Types for the JSON live in one place (`web/src/types.ts` or similar) and must match
  `docs/data-schema.md`. Handle `null` everywhere: many fields are missing for some funds.
- Every page shows the data date from `last_run.json` and a Thai disclaimer
  (ข้อมูลเพื่อการศึกษาเท่านั้น ไม่ใช่คำแนะนำการลงทุน; ผลการดำเนินงานในอดีตมิได้เป็นสิ่งยืนยันถึงผลการดำเนินงานในอนาคต).
- UI text is Thai; code and comments are English. Format numbers with `Intl.NumberFormat("th-TH")`;
  show net assets in ล้านบาท.
- Load per-fund JSON lazily; never fetch all `funds/*.json` at once.
- Run `npm run lint` and `npm run build` in `web/` before saying web work is done.
