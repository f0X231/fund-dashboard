# fund-dashboard

ระบบดึงข้อมูลกองทุนรวมไทยจาก [Finnomena](https://www.finnomena.com) ทุกวันด้วย GitHub Actions
เก็บไว้ใน repo นี้ แล้วแสดงผลบนเว็บ static ที่ host บน GitHub Pages

> สถานะ: ส่วน scraper และ workflow ดึงข้อมูลเสร็จแล้ว, ส่วนเว็บ (`web/`) และ `deploy-pages.yml` กำลังทำ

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

| คำสั่ง | ทำอะไร | เวลาโดยประมาณ (ทุกกอง) |
|---|---|---|
| `python -m scraper.run daily` | ผลตอบแทน + NAV เฉพาะวันที่ยังไม่มี | 20–40 นาที |
| `python -m scraper.run weekly` | รายชื่อกอง, overview, ค่าธรรมเนียม, พอร์ต | ~1 ชั่วโมง |
| `python -m scraper.run all` | weekly แล้วต่อด้วย daily | |
| `python -m scraper.run build` | สร้าง `web/public/data/` จาก `data/` | < 1 นาที |

ตัวเลือก: `--limit N` (N กองแรก), `--funds F000000QSX,F00000GWN2` (เฉพาะกองที่ระบุ), `--workers N`, `-v`

ครั้งแรกที่รัน daily จะดึง NAV ย้อนหลังทั้งหมด (`range=MAX`) ของทุกกอง จึงใช้เวลานานกว่าปกติ (1–2 ชั่วโมง)

### ตั้งค่าผ่าน environment variable

| ตัวแปร | ค่าเริ่มต้น | ความหมาย |
|---|---|---|
| `FD_MIN_INTERVAL` | `0.35` | ระยะห่างขั้นต่ำระหว่าง request (วินาที) ใช้ร่วมกันทุก thread |
| `FD_WORKERS` | `3` | จำนวน request ที่รอคำตอบพร้อมกันได้ |
| `FD_TIMEOUT` | `20` | timeout ต่อ request (วินาที) |
| `FD_MAX_RETRIES` | `4` | จำนวนครั้งที่ลองใหม่เมื่อเจอ timeout / 5xx / 429 |
| `FD_RATE_LIMIT_WAIT` | `60` | รอกี่วินาทีเมื่อโดน 429 (ถ้า server ไม่บอก Retry-After) |
| `FD_SITE_INDICATOR_ROWS` | `500` | จำนวนวันล่าสุดของ indicator ที่ส่งไปหน้าเว็บ |

## การทำงานโดยละเอียด

### การดึงข้อมูล
- ทุก request ผ่าน rate limiter กลาง (ค่าเริ่มต้นไม่เกิน ~3 request/วินาที)
- timeout, การเชื่อมต่อหลุด และ HTTP 5xx จะลองใหม่แบบ exponential backoff; HTTP 429 จะหยุดทุก thread ตาม `Retry-After`
- HTTP 4xx อื่น (เช่น 404 ไม่พบกอง) ไม่ลองซ้ำ
- **กองที่พลาดจะถูกข้าม** และบันทึกใน `data/meta/last_run.json` โดยข้อมูลเดิมของกองนั้นยังอยู่ งานทั้งหมดจะไม่ล้ม
  (exit code เป็น 2 เฉพาะเมื่อ request ในขั้นหลักล้มเหลวทั้งหมด เช่น API ล่ม)

### NAV แบบ incremental
1. อ่านวันที่ล่าสุดในไฟล์ `data/nav/{fund_id}.csv`
2. ถ้า `data_date` ใน performance บอกว่า API ยังไม่มี NAV ใหม่กว่าในไฟล์ จะข้ามโดยไม่ยิง request
3. ไม่อย่างนั้นจะเลือก range ที่เล็กที่สุดที่ครอบคลุมช่วงที่ขาด (`1W`, `1M`, `3M`, `1Y`, `MAX`) และเพิ่มเฉพาะวันที่ยังไม่มี

ไฟล์ NAV เก็บแค่ `date,value,amount` ส่วน indicator คำนวณตอน build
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

### ข้อมูลสำหรับเว็บ (`web/public/data/`)
สร้างตอน deploy จึงไม่ถูก commit

| ไฟล์ | เนื้อหา |
|---|---|
| `last_run.json` | สำเนาจาก `data/meta/` สำหรับแสดงวันที่ข้อมูลล่าสุด |
| `funds.json` | ตารางกองทั้งหมดสำหรับ Screener (`{columns, rows}`) |
| `filters.json` | ตัวเลือก filter: ประเภท, บลจ., ระดับความเสี่ยง, ประเภทภาษี |
| `market.json` | จำนวนกอง ขนาดรวม และ median return 1/3/5 ปี ตามประเภท, บลจ., ความเสี่ยง, ภาษี |
| `funds/{fund_id}.json` | รายละเอียดกอง, ผลตอบแทนเทียบค่าเฉลี่ยกลุ่ม, ผลตอบแทนรายปี, พอร์ต, NAV + indicator |

NAV ในไฟล์กองเก็บวันที่แบบระยะห่าง: `t0` คือวันแรก, `dt[i]` คือจำนวนวันจากแถวก่อนหน้า
และ indicator มีเฉพาะ `FD_SITE_INDICATOR_ROWS` แถวสุดท้าย (เริ่มที่ index `ind_from`)

## GitHub Actions

| workflow | เวลา | ทำอะไร |
|---|---|---|
| `daily-update.yml` | จันทร์–ศุกร์ 22:00 น. (ไทย) | `scraper.run daily` แล้ว commit ถ้าข้อมูลเปลี่ยน |
| `weekly-update.yml` | อาทิตย์ 03:00 น. (ไทย) | `scraper.run weekly` แล้ว commit ถ้าข้อมูลเปลี่ยน |
| `tests.yml` | ทุก push/PR ที่แก้ scraper | pytest |

- ทั้งสองงานใช้ `concurrency: data-update` จึงไม่รันทับกัน
- `scripts/commit-data.sh` จะไม่ commit ถ้าไฟล์ที่เปลี่ยนมีแค่ `last_run.json` (ซึ่งเปลี่ยนทุกรอบเพราะมีเวลา)
- กดรันเองได้ที่แท็บ Actions → เลือก workflow → *Run workflow* (ใส่ `limit` เพื่อทดสอบกับไม่กี่กองได้)
- ต้องเปิดสิทธิ์ให้ workflow เขียน repo ได้: Settings → Actions → General → Workflow permissions → *Read and write permissions*

## นำเข้าข้อมูลเดิมจาก notebook

ถ้ามีไฟล์ `fund_list.csv`, `overview.csv`, `performance.csv`, `portfolio.csv` ใน `data/raw/`
และ `{fund_id}_nav.csv` ใน `data/nav/` สามารถแปลงเป็นรูปแบบใหม่ได้ด้วย

```bash
python -m scraper.import_legacy          # ไม่ทับไฟล์ที่มีอยู่แล้ว (ใช้ --force เพื่อทับ)
```

ไฟล์ต้นฉบับอยู่ใน `.gitignore` จึงไม่ถูก commit
