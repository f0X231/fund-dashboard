# fund-dashboard

ระบบดึงข้อมูลกองทุนรวมไทยจาก [Finnomena](https://www.finnomena.com) ทุกวันด้วย GitHub Actions
เก็บไว้ใน repo นี้ แล้วแสดงผลบนเว็บ static ที่ host บน GitHub Pages

> สถานะ: scraper, workflow ดึงข้อมูล, เว็บ (`web/`) และ `deploy-pages.yml` เสร็จแล้ว
> เว็บ: https://f0x231.github.io/fund-dashboard/

## โครงสร้าง

```
scraper/                 โค้ด Python (แปลงจาก notebooks/finnomena.ipynb)
  client.py              เรียก API: retry, timeout, rate limit, ดึงหลายกองพร้อมกัน
  fetch_funds.py         รายชื่อกอง, overview, ค่าธรรมเนียม, ผลตอบแทน
  fetch_portfolio.py     พอร์ต (top holdings, สินทรัพย์, อุตสาหกรรม, ภูมิภาค)
  fetch_nav.py           NAV รายวันแบบ incremental
  indicators.py          EMA, MACD, RSI, Stochastic, Bollinger, streak
  clean.py               แตก JSON พอร์ต, แยก region/market, กรองกองที่ปิด, จัดการค่าว่าง
  build_site_data.py     สร้าง JSON ขนาดเล็กให้เว็บที่ web/public/data/
  run.py                 คำสั่งหลัก (daily / weekly / all / build)
  import_legacy.py       นำเข้าไฟล์ CSV เดิมจาก notebook (ใช้ครั้งเดียว)
data/
  raw/*.jsonl            ข้อมูลดิบจาก API กองละ 1 บรรทัด เรียงตาม fund_id
  nav/{fund_id}.csv      NAV รายวัน: date, value, amount
  meta/last_run.json     เวลารันล่าสุด, วันที่ข้อมูล, จำนวนกอง, error ของแต่ละงาน
tests/                   pytest สำหรับ clean, indicators และ logic การดึงข้อมูล
.github/workflows/       daily-update, weekly-update, tests
notebooks/               notebook ต้นฉบับ (เก็บไว้อ้างอิง)
```

## เริ่มใช้งานบนเครื่อง

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python -m pytest                          # รันเทสต์
python -m scraper.run all --limit 5       # ทดลองดึงจริง 5 กอง
python -m scraper.run build               # สร้าง JSON ให้เว็บ
```

### คำสั่ง

| คำสั่ง | ทำอะไร | request ต่อรอบ (ทุกกอง) | เวลาโดยประมาณ |
|---|---|---|---|
| `python -m scraper.run daily` | ผลตอบแทน + NAV เฉพาะวันที่ยังไม่มี | ~6,600 | ~8 ชั่วโมง |
| `python -m scraper.run weekly` | รายชื่อกอง, overview, ค่าธรรมเนียม, พอร์ต | ~10,300 | ~12.5 ชั่วโมง |
| `python -m scraper.run all` | weekly แล้วต่อด้วย daily | | |
| `python -m scraper.run build` | สร้าง `web/public/data/` จาก `data/` | 0 | < 1 นาที |

ตัวเลือก: `--limit N` (N กองแรก), `--funds F000000QSX,F00000GWN2` (เฉพาะกองที่ระบุ), `-v`
โหมดทดสอบ (`--limit` / `--funds`) ไม่แตะจุดที่ค้างไว้ของรอบปกติ

เวลาคิดจาก: เว้นระยะเฉลี่ย 2.75 วินาที + พักยาวเฉลี่ย 60 วินาทีทุก 50 request (≈1.2 วินาที/request)
+ เวลาตอบกลับ ~0.4 วินาที ≈ 4.35 วินาทีต่อ request หรือ ~4,100 request ต่อการรัน 300 นาที
ซึ่งไม่พอสำหรับหนึ่งรอบเต็ม จึงแบ่งเป็นหลายครั้ง (ดู [การแบ่งรอบและทำต่อ](#การแบ่งรอบและทำต่อ))

### ตั้งค่าผ่าน environment variable

| ตัวแปร | ค่าเริ่มต้น | ความหมาย |
|---|---|---|
| `FINNOMENA_MIN_DELAY` / `FINNOMENA_MAX_DELAY` | `1.5` / `4` | เว้นระยะแบบสุ่มระหว่าง request (วินาที) |
| `FINNOMENA_BATCH_SIZE` | `50` | พักยาวหลังทุก ๆ กี่ request |
| `FINNOMENA_BATCH_PAUSE_MIN` / `_MAX` | `30` / `90` | ระยะพักยาวแบบสุ่ม (วินาที) |
| `FINNOMENA_TIMEOUT` | `30` | timeout ต่อ request (วินาที) |
| `FINNOMENA_MAX_RETRIES` | `5` | ลองใหม่สูงสุดกี่ครั้งเมื่อเจอ 429 / 5xx / timeout |
| `FINNOMENA_BACKOFF_BASE` | `5` | backoff ของ 5xx และ timeout: ~5, 10, 20, 40, 80 วินาที (+ jitter) |
| `FINNOMENA_BACKOFF_BASE_429` | `30` | backoff ของ 429 ที่ไม่มี `Retry-After`: ~30, 60 วินาที (+ jitter) |
| `FINNOMENA_BACKOFF_CAP` | `300` | backoff สูงสุดต่อครั้ง (วินาที) |
| `FINNOMENA_MAX_RETRY_AFTER` | `900` | ถ้า `Retry-After` นานกว่านี้ จะหยุดรอบนี้แทนการรอ |
| `FINNOMENA_MAX_CONSECUTIVE_429` | `3` | โดน 429 ติดกันกี่ครั้งจึงหยุดรอบนี้ |
| `FINNOMENA_TIME_BUDGET_MIN` | `300` | เวลาดึงข้อมูลสูงสุดต่อการรัน (นาที) `0` = ไม่จำกัด |
| `FINNOMENA_DAILY_MIN_GAP_HOURS` / `FINNOMENA_WEEKLY_MIN_GAP_HOURS` | `12` / `96` | รอบที่ครบแล้วต้องห่างกันอย่างน้อยกี่ชั่วโมงจึงเริ่มรอบใหม่ |

## การทำงานโดยละเอียด

### การดึงข้อมูล
เรียก API อย่างสุภาพ (`scraper/client.py`):
- **ทีละ request เท่านั้น** ไม่มีการรันขนาน ใช้ `requests.Session` เดียวตลอดการรัน
- เว้นระยะแบบสุ่ม 1.5–4 วินาทีระหว่าง request และพักยาวแบบสุ่ม 30–90 วินาทีหลังทุก 50 request
- 429, 5xx, timeout: ลองใหม่สูงสุด 5 ครั้งแบบ exponential backoff + jitter ถ้ามี `Retry-After` จะรอตามนั้น
- โดน 429 ติดกัน 3 ครั้ง (หรือ `Retry-After` นานเกิน 15 นาที) จะ**หยุดรอบนี้** บันทึกจุดที่ค้าง แล้วรอบถัดไปทำต่อ
- HTTP 4xx อื่น (เช่น 404 ไม่พบกอง) ไม่ลองซ้ำ
- User-Agent บอกตรง ๆ ว่าเป็นสคริปต์ของโปรเจคนี้ (`fund-dashboard-scraper/... (+repo URL)`)
  ไม่ปลอมเป็นเบราว์เซอร์ ไม่หมุน proxy หรือ header
- **กองที่พลาดจะถูกข้าม** และบันทึกใน `data/meta/last_run.json` โดยข้อมูลเดิมของกองนั้นยังอยู่ งานทั้งหมดจะไม่ล้ม
- exit code: `0` ปกติ (รวมถึงหยุดเพราะหมดเวลา), `2` ทุก request ล้มเหลว (เช่น API ล่ม), `3` หยุดเพราะโดน rate limit

### การแบ่งรอบและทำต่อ
งานหนึ่ง "รอบ" (cycle) คือการไล่ครบทุกกองตามลำดับ `fund_id` ซึ่งใช้เวลาเกินกว่าที่ GitHub Actions
ให้ต่องาน (6 ชั่วโมง) แต่ละครั้งที่รันจึงทำงานไม่เกิน `FINNOMENA_TIME_BUDGET_MIN` แล้วบันทึกจุดที่ค้างไว้ใน
`last_run.json` → `resume.<job>` (`next_fund_id`, `done`, `total`, `last_stop_reason`) ครั้งถัดไปจะเริ่มจากกองนั้น
เมื่อครบรอบจะบันทึก `completed_at` และยังไม่เริ่มรอบใหม่จนกว่าจะห่างจากรอบก่อนตาม `*_MIN_GAP_HOURS`

- daily: รันวันละ 2 ครั้ง (22:00 และ 05:00 น.) รวม ~10 ชั่วโมงต่อวัน พอสำหรับรอบละ ~8 ชั่วโมง
- weekly: รัน 3 ครั้งช่วงสุดสัปดาห์ (เสาร์ 08:00, เสาร์ 14:00, อาทิตย์ 08:00 น.) พอสำหรับรอบละ ~12.5 ชั่วโมง
- ถ้ารอบไหนช้ากว่าที่คาด (เช่นโดน 429 บ่อย) ครั้งถัดไปก็จะทำต่อเอง กองท้าย ๆ จะได้ข้อมูลช้าลงหนึ่งรอบ
- `scripts/commit-data.sh` commit `last_run.json` ทุกครั้งที่ `resume` เปลี่ยน ไม่อย่างนั้นครั้งถัดไปจะเริ่มจากจุดเดิม
- `last_run.json` → `jobs.<job>.stats` บันทึกจำนวน request, 429, 5xx, retry, จำนวนครั้งที่พักยาว และเวลาที่ใช้รอ

### NAV แบบ incremental
1. อ่านวันที่ล่าสุดในไฟล์ `data/nav/{fund_id}.csv`
2. ถ้า `data_date` ใน performance บอกว่า API ยังไม่มี NAV ใหม่กว่าในไฟล์ จะข้ามโดยไม่ยิง request
3. ไม่อย่างนั้นจะเลือก range ที่เล็กที่สุดที่ครอบคลุมช่วงที่ขาด (`1W`, `1M`, `3M`, `1Y`, `MAX`) และเพิ่มเฉพาะวันที่ยังไม่มี

ไฟล์ NAV เก็บแค่ `date,value,amount` ส่วน indicator ไม่ถูกเก็บ (เว็บคำนวณเองตอนเปิดกราฟ)
(notebook เดิมเก็บ 26 คอลัมน์ ประมาณ 1 MB ต่อกอง ถ้าเก็บทุกกองจะเกิน 3 GB)

### การทำความสะอาด (clean.py)
- แตก JSON ใน `top_holdings`, `asset_allocation`, `global_stock_sector`, `regional_exposure` เป็นตารางยาว
- `regional_exposure` ในข้อมูลดิบมีทั้งภูมิภาค (เช่น `Asia - Emerging`) และประเภทตลาด (`Emerging Market`, `Developed Country`)
  ปนกันจนรวมได้ 200% จึงแยกเป็น `region` และ `market` ซึ่งแต่ละส่วนรวมได้ 100%
- ตัดกองที่ `sec_is_active` เป็นเท็จ (ค่าว่างถือว่ายังเปิดอยู่)
- `net_assets` ที่เป็น 0 หรือติดลบถือว่าไม่มีข้อมูล; ค่า `"-"`, `""`, `"N/A"` แปลงเป็นค่าว่าง
- ค่าธรรมเนียมใช้ค่าที่เก็บจริง (`actual_value`) จาก `/fee` ถ้าไม่มีจะใช้ค่าจาก overview
- ประเภทภาษีใช้ `fund_tax_type` ถ้าว่างจะใช้ `tax_saving_fund` (เช่น `RMF - Equity` → `RMF`)

### Indicators
คำนวณเหมือน notebook: EMA 20/50/90/200, MACD (12, 26, 9), RSI 14 (Wilder) + signal (EMA 5),
Stochastic 14/3 (ใช้ NAV แทน high/low เพราะกองทุนไม่มี high/low), Bollinger 20/2
และ streak (นับวันต่อเนื่องที่ NAV อยู่เหนือ EMA หรือ MACD อยู่เหนือ signal ค่าติดลบคือจำนวนวันที่อยู่ต่ำกว่า)

ตรวจกับไฟล์ NAV เดิมจาก notebook แล้ว ค่าตรงกัน (ต่างไม่เกิน 1e-13) ยกเว้น streak ที่ notebook รุ่นเดือน ส.ค. 2025
ให้ค่า 0 แทนค่าติดลบ ส่วนโค้ดนี้ทำตาม notebook รุ่นล่าสุด

กราฟบนเว็บคำนวณ indicator ในเบราว์เซอร์ด้วย `web/src/lib/indicators.ts` ซึ่งพอร์ตอัลกอริทึมของ pandas มาตรง ๆ
และมี test เทียบกับค่าจาก Python ทุกแถว (ต่างไม่เกิน 1e-9) `scraper/indicators.py` ยังเป็นตัวจริง
ถ้าแก้สูตรต้องแก้ทั้งสองที่ แล้วสร้าง fixture ใหม่ด้วย `.venv/bin/python -m scripts.make_indicator_fixture`

### ข้อมูลสำหรับเว็บ (`web/public/data/`)
สร้างตอน deploy จึงไม่ถูก commit

| ไฟล์ | เนื้อหา |
|---|---|
| `meta.json` | วันที่ข้อมูลล่าสุดและเวลาอัปเดต (จาก `last_run.json`) แสดงทุกหน้า |
| `funds.json` | ตารางกองที่ยังเปิดอยู่สำหรับหน้าแรก (`{columns, rows}`) |
| `filters.json` | ตัวเลือก filter: ประเภท, บลจ., ระดับความเสี่ยง, ประเภทภาษี |
| `market.json` | จำนวนกอง ขนาดรวม และ median return 1/3/5 ปี ตามประเภท, บลจ., ความเสี่ยง, ภาษี |
| `funds/{fund_id}.json` | รายละเอียดกอง, ผลตอบแทนเทียบค่าเฉลี่ยกลุ่ม, ผลตอบแทนรายปี, พอร์ต |
| `nav/{fund_id}.json` | NAV รายวันทั้งหมด (โหลดเฉพาะตอนเปิดหน้ากองหรือหน้าเทียบ) |

NAV ในไฟล์ `nav/` เก็บวันที่แบบระยะห่าง: `t0` คือวันแรก, `dt[i]` คือจำนวนวันจากแถวก่อนหน้า
ไม่มี indicator ในไฟล์ เว็บคำนวณจาก NAV ทั้งหมดเอง (ไฟล์เล็กลงราว 70% และมี indicator ครบทุกช่วงเวลา)

## GitHub Actions

| workflow | เวลา | ทำอะไร |
|---|---|---|
| `daily-update.yml` | จันทร์–ศุกร์ 22:00 น. และอังคาร–เสาร์ 05:00 น. (ไทย) | `scraper.run daily` ทำต่อจากจุดที่ค้าง แล้ว commit ถ้าข้อมูลเปลี่ยน |
| `weekly-update.yml` | เสาร์ 08:00, 14:00 และอาทิตย์ 08:00 น. (ไทย) | `scraper.run weekly` ทำต่อจากจุดที่ค้าง แล้ว commit ถ้าข้อมูลเปลี่ยน |
| `tests.yml` | ทุก push/PR ที่แก้ scraper หรือ web | pytest และ lint/test/build ของเว็บ |
| `deploy-pages.yml` | push เข้า `main` และหลัง daily/weekly รันจบ | สร้าง JSON + build เว็บ แล้ว deploy ขึ้น GitHub Pages |

- ทั้งสองงานใช้ `concurrency: data-update` จึงไม่รันทับกัน
- `scripts/commit-data.sh` จะไม่ commit ถ้าไฟล์ที่เปลี่ยนมีแค่ `last_run.json` (ซึ่งเปลี่ยนทุกรอบเพราะมีเวลา)
- กดรันเองได้ที่แท็บ Actions → เลือก workflow → *Run workflow* (ใส่ `limit` เพื่อทดสอบกับไม่กี่กองได้)
- ต้องเปิดสิทธิ์ให้ workflow เขียน repo ได้: Settings → Actions → General → Workflow permissions → *Read and write permissions*
- ต้องเปิด Pages: Settings → Pages → Source → *GitHub Actions*
- `deploy-pages` ที่ต่อจาก daily/weekly (`workflow_run`) ทำงานเฉพาะบน branch หลัก (`main`)

## เว็บ (`web/`)

Vite + React + TypeScript + ECharts, route แบบ hash (`#/fund/F00000XXXX`) และ base `/fund-dashboard/`

| หน้า | เนื้อหา |
|---|---|
| `#/` | ตารางกอง ค้นหาชื่อ/รหัส, กรองประเภท กลุ่ม AIMC บลจ. ความเสี่ยง, เรียงตามผลตอบแทนหรือค่าธรรมเนียม |
| `#/risk` | กราฟกระจายความผันผวนเทียบผลตอบแทน คลิกจุดเพื่อเปิดหน้ากอง |
| `#/fund/{id}` | ข้อมูลกอง, ผลตอบแทนแต่ละช่วง, พอร์ต, กราฟ NAV + EMA/Bollinger และ MACD/RSI/Stochastic |
| `#/compare?ids=A,B` | เทียบผลตอบแทนสะสม 2–4 กอง |

```bash
python -m scraper.run build     # สร้าง web/public/data/ ก่อน
cd web
npm ci
npm run dev                     # http://localhost:5173/fund-dashboard/
npm test && npm run lint && npm run build
```

## นำเข้าข้อมูลเดิมจาก notebook

ถ้ามีไฟล์ `fund_list.csv`, `overview.csv`, `performance.csv`, `portfolio.csv` ใน `data/raw/`
และ `{fund_id}_nav.csv` ใน `data/nav/` สามารถแปลงเป็นรูปแบบใหม่ได้ด้วย

```bash
python -m scraper.import_legacy          # ไม่ทับไฟล์ที่มีอยู่แล้ว (ใช้ --force เพื่อทับ)
```

ไฟล์ต้นฉบับอยู่ใน `.gitignore` จึงไม่ถูก commit
