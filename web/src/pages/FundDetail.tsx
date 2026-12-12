import { useMemo, useState } from "react";
import { EChart, type EChartsOption } from "../components/EChart";
import { Status } from "../components/Layout";
import { compareStore, useCompare } from "../lib/compare";
import { useData } from "../lib/data";
import { millionBaht, num, pct, signClass, thaiDate } from "../lib/format";
import { computeIndicators } from "../lib/indicators";
import { decodeNav, RANGE_LABEL, RANGES, rangeStart, startIndex, type Range } from "../lib/nav";
import { href, MAX_COMPARE } from "../lib/route";
import type { FundDetail as Detail, NavFile, Period, Section } from "../types/data";
import { EMA_KEYS, NAV_CHART_HEIGHT, navChartOption, type Overlays } from "./navChart";

const PERIODS: [Period, string][] = [
  ["1m", "1 เดือน"], ["3m", "3 เดือน"], ["6m", "6 เดือน"], ["1y", "1 ปี"],
  ["3y", "3 ปี*"], ["5y", "5 ปี*"], ["10y", "10 ปี*"],
];

export function FundDetail({ id }: { id: string }) {
  const detail = useData<Detail>(`funds/${encodeURIComponent(id)}.json`);
  const d = detail.data;
  return (
    <Status loading={detail.loading} error={detail.error ? `ไม่พบกองทุน ${id}` : null}>
      {d && <DetailBody d={d} />}
    </Status>
  );
}

function DetailBody({ d }: { d: Detail }) {
  const compare = useCompare();
  const inCompare = compare.includes(d.fund_id);
  return (
    <article className="detail">
      <p><a href="#/">← กลับไปตารางกองทุน</a></p>
      <header className="detail-head">
        <div>
          <h1>{d.short_code ?? d.fund_id}</h1>
          <p className="lead">{d.name_th}</p>
          {d.name_en && <p className="muted">{d.name_en}</p>}
          <p className="tags">
            {[d.amc_name_en, d.aimc_broad_category_name_th, d.aimc_category_name_th].filter(Boolean).map((t) => <span key={t} className="tag">{t}</span>)}
            {d.risk_level !== null && <span className="tag risk">ความเสี่ยง {d.risk_level}</span>}
            {d.tax_type && <span className="tag tax">{d.tax_type}</span>}
          </p>
        </div>
        <div className="head-actions">
          {d.has_nav && (
            <button type="button" className={inCompare ? "secondary" : ""}
              disabled={!inCompare && compare.length >= MAX_COMPARE} onClick={() => compareStore.toggle(d.fund_id)}>
              {inCompare ? "เอาออกจากการเทียบ" : "+ เพิ่มเข้าการเทียบ"}
            </button>
          )}
          {compare.length > 0 && <a href={href({ page: "compare", ids: compare })}>ไปหน้าเทียบ ({compare.length})</a>}
          {d.fund_fact_sheet && <a href={d.fund_fact_sheet} target="_blank" rel="noopener noreferrer">หนังสือชี้ชวน (PDF)</a>}
        </div>
      </header>

      <section aria-labelledby="facts">
        <h2 id="facts">ข้อมูลพื้นฐาน</h2>
        <dl className="facts">
          <Fact label="NAV ล่าสุด" value={d.snapshot ? `${num(d.snapshot.nav, 4)} (${thaiDate(d.snapshot.nav_last_date)})` : "–"} />
          <Fact label="ขนาดกอง" value={millionBaht(d.net_assets)} />
          <Fact label="วันจดทะเบียน" value={thaiDate(d.inception_date)} />
          <Fact label="นโยบายปันผล" value={d.dividend_policy ?? "–"} />
          <Fact label="ลงทุนขั้นต่ำ" value={d.minimum_initial !== null ? `${num(d.minimum_initial)} บาท` : "–"} />
          <Fact label="ค่าธรรมเนียมการจัดการ" value={pct(d.fee_management, false)} />
          <Fact label="ค่าใช้จ่ายรวม (ต่อปี)" value={pct(d.fee_total_expense, false)} />
          <Fact label="ค่าธรรมเนียมขาย / รับซื้อคืน" value={`${pct(d.fee_front_end, false)} / ${pct(d.fee_back_end, false)}`} />
          {d.main_feeder_fund && <Fact label="กองทุนหลัก" value={d.main_feeder_fund} />}
        </dl>
        {(d.fund_short_desc || d.investment_strategy) && (
          <details>
            <summary>นโยบายการลงทุน</summary>
            <p>{d.fund_short_desc ?? d.investment_strategy}</p>
          </details>
        )}
      </section>

      <section aria-labelledby="perf">
        <h2 id="perf">ผลตอบแทนแต่ละช่วงเวลา</h2>
        <div className="table-scroll">
          <table className="perf">
            <thead>
              <tr><th scope="col">ช่วงเวลา</th>{PERIODS.map(([, l]) => <th key={l} scope="col" className="num">{l}</th>)}</tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">กองทุน</th>
                {PERIODS.map(([p]) => <td key={p} className={`num ${signClass(d.performance[p]?.fund)}`}>{pct(d.performance[p]?.fund)}</td>)}
              </tr>
              <tr>
                <th scope="row">ค่าเฉลี่ยกลุ่ม</th>
                {PERIODS.map(([p]) => <td key={p} className="num muted">{pct(d.performance[p]?.category_avg)}</td>)}
              </tr>
            </tbody>
          </table>
        </div>
        <p className="muted small">* เฉลี่ยต่อปี · ค่าเฉลี่ยกลุ่มคือค่าเฉลี่ยของกองในกลุ่ม {d.aimc_category_name_th ?? "AIMC เดียวกัน"}</p>
        {d.returns_year.length > 0 && <YearlyChart d={d} />}
      </section>

      <NavSection fundId={d.fund_id} hasNav={d.has_nav} />

      <section aria-labelledby="port">
        <h2 id="port">สัดส่วนการลงทุน</h2>
        <div className="port-grid">
          <Bars title="ประเภทสินทรัพย์" s={d.portfolio.asset} />
          <Bars title="อุตสาหกรรม" s={d.portfolio.sector} />
          <Bars title="ภูมิภาค" s={d.portfolio.region} />
          <Bars title="ประเภทตลาด" s={d.portfolio.market} />
          <Bars title="10 อันดับหลักทรัพย์ที่ลงทุน" s={d.portfolio.top_holdings} />
        </div>
      </section>
    </article>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (<div><dt>{label}</dt><dd>{value}</dd></div>);
}

function Bars({ title, s }: { title: string; s: Section | null }) {
  if (!s || s.items.length === 0) return (
    <div className="bars"><h3>{title}</h3><p className="muted">ไม่มีข้อมูล</p></div>
  );
  const max = Math.max(...s.items.map(([, p]) => Math.abs(p)), 1);
  return (
    <div className="bars">
      <h3>{title}</h3>
      <ul>
        {s.items.map(([name, p], i) => (
          <li key={`${name}-${i}`}>
            <span className="bar-label">{name}</span>
            <span className="bar-track" aria-hidden="true"><span className="bar-fill" style={{ width: `${(Math.abs(p) / max) * 100}%` }} /></span>
            <span className="bar-value">{num(p)}%</span>
          </li>
        ))}
      </ul>
      {s.date && <p className="muted small">ข้อมูล ณ {thaiDate(s.date)}</p>}
    </div>
  );
}

function YearlyChart({ d }: { d: Detail }) {
  const option = useMemo<EChartsOption>(() => ({
    animation: false,
    color: ["#2563eb", "#94a3b8"],
    legend: { top: 0 },
    grid: { left: 48, right: 12, top: 32, bottom: 28 },
    tooltip: { trigger: "axis", valueFormatter: (v: unknown) => (typeof v === "number" ? pct(v) : "–") },
    xAxis: { type: "category", data: d.returns_year.map((r) => String(r.year + 543)) },
    yAxis: { type: "value", axisLabel: { formatter: "{value}%" } },
    series: [
      { name: "กองทุน", type: "bar", data: d.returns_year.map((r) => r.fund) },
      { name: "ค่าเฉลี่ยกลุ่ม", type: "bar", data: d.returns_year.map((r) => r.category_avg) },
    ],
  }), [d.returns_year]);
  return (
    <>
      <h3>ผลตอบแทนรายปี (พ.ศ.) เทียบค่าเฉลี่ยกลุ่ม</h3>
      <EChart option={option} height={260} ariaLabel="กราฟแท่งผลตอบแทนรายปีของกองเทียบค่าเฉลี่ยกลุ่ม" />
    </>
  );
}

function NavSection({ fundId, hasNav }: { fundId: string; hasNav: boolean }) {
  const file = useData<NavFile>(hasNav ? `nav/${encodeURIComponent(fundId)}.json` : null);
  const [range, setRange] = useState<Range>("1Y");
  const [overlays, setOverlays] = useState<Overlays>({
    ema: { EMA20: false, EMA50: true, EMA90: false, EMA200: true }, bollinger: false,
  });
  const nav = useMemo(() => (file.data ? decodeNav(file.data) : null), [file.data]);
  // computed once per fund over the full history; switching ranges only slices
  const ind = useMemo(() => (nav ? computeIndicators(nav.values) : null), [nav]);
  const from = useMemo(() => {
    if (!nav || nav.dates.length === 0) return 0;
    return startIndex(nav.dates, rangeStart(nav.dates[nav.dates.length - 1] as string, range));
  }, [nav, range]);
  const option = useMemo(
    () => (nav && ind ? navChartOption(nav, ind, from, overlays) : null),
    [nav, ind, from, overlays],
  );

  return (
    <section aria-labelledby="navh">
      <h2 id="navh">กราฟ NAV และ indicator</h2>
      {!hasNav ? <p className="notice">ยังไม่มีข้อมูล NAV ของกองนี้</p> : (
        <Status loading={file.loading} error={file.error}>
          <div className="chart-controls">
            <fieldset className="segmented">
              <legend>ช่วงเวลา</legend>
              {RANGES.map((r) => (
                <button key={r} type="button" aria-pressed={range === r} onClick={() => setRange(r)}>{RANGE_LABEL[r]}</button>
              ))}
            </fieldset>
            <fieldset className="toggles">
              <legend>เส้นบนกราฟ NAV</legend>
              {EMA_KEYS.map((k) => (
                <label key={k}>
                  <input type="checkbox" checked={overlays.ema[k]}
                    onChange={(e) => setOverlays((o) => ({ ...o, ema: { ...o.ema, [k]: e.target.checked } }))} />
                  {k.replace("EMA", "EMA ")}
                </label>
              ))}
              <label>
                <input type="checkbox" checked={overlays.bollinger}
                  onChange={(e) => setOverlays((o) => ({ ...o, bollinger: e.target.checked }))} />
                Bollinger (20, 2)
              </label>
            </fieldset>
          </div>
          {option && <EChart option={option} height={NAV_CHART_HEIGHT} ariaLabel="กราฟ NAV พร้อม EMA, Bollinger, MACD, RSI และ Stochastic" />}
          <p className="muted small">indicator คำนวณจาก NAV ทั้งหมดของกอง ช่วงแรกของกองที่เพิ่งจดทะเบียน (เช่น EMA200 ในช่วง 200 วันแรก) อาจยังไม่นิ่ง</p>
        </Status>
      )}
    </section>
  );
}
