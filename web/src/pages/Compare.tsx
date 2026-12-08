import { useEffect, useMemo, useState } from "react";
import { EChart, type EChartsOption } from "../components/EChart";
import { Status } from "../components/Layout";
import { compareStore, useCompare } from "../lib/compare";
import { fetchData } from "../lib/data";
import { pct, signClass } from "../lib/format";
import { commonStart, cumulativeReturn, decodeNav, RANGE_LABEL, RANGES, rangeStart, type NavSeries, type Range } from "../lib/nav";
import { href, MAX_COMPARE } from "../lib/route";
import type { FundRow, NavFile } from "../types/data";
import { useFunds } from "./Home";

const COLORS = ["#2563eb", "#dc2626", "#16a34a", "#d97706"];

export function Compare({ ids: fromUrl }: { ids: string[] }) {
  const funds = useFunds();
  const stored = useCompare();
  // the URL wins (shareable links); otherwise use the selection from the table
  const ids = fromUrl.length ? fromUrl : stored;
  useEffect(() => {
    if (fromUrl.length) compareStore.replace(fromUrl);
  }, [fromUrl]);

  const [range, setRange] = useState<Range>("1Y");
  const [navs, setNavs] = useState<Record<string, NavSeries | "error">>({});
  const [text, setText] = useState("");

  useEffect(() => {
    let alive = true;
    for (const id of ids) {
      if (navs[id]) continue;
      fetchData<NavFile>(`nav/${encodeURIComponent(id)}.json`).then(
        (f) => alive && setNavs((n) => ({ ...n, [id]: decodeNav(f) })),
        () => alive && setNavs((n) => ({ ...n, [id]: "error" })),
      );
    }
    return () => {
      alive = false;
    };
  }, [ids, navs]);

  const byId = useMemo(() => new Map(funds.rows.map((f) => [f.fund_id, f])), [funds.rows]);
  const ready = ids.map((id) => navs[id]).filter((n): n is NavSeries => !!n && n !== "error");

  const option = useMemo<EChartsOption | null>(() => {
    if (ready.length === 0) return null;
    const lastDates = ready.map((n) => n.dates[n.dates.length - 1] ?? "");
    const last = lastDates.sort().at(-1) ?? "";
    const start = commonStart(ready, rangeStart(last, range));
    return {
      animation: false,
      color: COLORS,
      legend: { top: 0, type: "scroll" },
      grid: { left: 52, right: 16, top: 36, bottom: 56 },
      tooltip: { trigger: "axis", valueFormatter: (v: unknown) => (typeof v === "number" ? pct(v) : "–") },
      xAxis: { type: "time" },
      yAxis: { type: "value", axisLabel: { formatter: "{value}%" }, scale: true },
      dataZoom: [{ type: "inside" }, { type: "slider", height: 18, bottom: 8 }],
      series: ids
        .map((id) => ({ id, nav: navs[id] }))
        .filter((x): x is { id: string; nav: NavSeries } => !!x.nav && x.nav !== "error")
        .map(({ id, nav }) => ({
          name: byId.get(id)?.short_code ?? id,
          type: "line",
          showSymbol: false,
          data: cumulativeReturn(nav.dates, nav.values, start),
        })),
    };
  }, [ids, navs, ready, range, byId]);

  const candidates = useMemo(() => {
    const t = text.trim().toLowerCase();
    if (!t) return [];
    return funds.rows
      .filter((f) => f.has_nav && !ids.includes(f.fund_id))
      .filter((f) => `${f.short_code ?? ""} ${f.name_th ?? ""}`.toLowerCase().includes(t))
      .slice(0, 8);
  }, [funds.rows, text, ids]);

  const setIds = (next: string[]) => {
    compareStore.replace(next);
    window.location.hash = href({ page: "compare", ids: next });
  };

  return (
    <Status loading={funds.loading} error={funds.error}>
      <h1>เทียบกองทุน</h1>
      <p className="muted">เลือก 2 ถึง {MAX_COMPARE} กอง แสดงผลตอบแทนสะสมจากวันเริ่มต้นเดียวกัน (กองที่มีข้อมูลสั้นที่สุดเป็นตัวกำหนดวันเริ่ม)</p>

      <ul className="chips" aria-label="กองที่เลือก">
        {ids.map((id, i) => (
          <li key={id} style={{ borderColor: COLORS[i] }}>
            <a href={href({ page: "fund", id })}>{byId.get(id)?.short_code ?? id}</a>
            {navs[id] === "error" && <span className="muted"> (ไม่มีข้อมูล NAV)</span>}
            <button type="button" aria-label={`เอา ${byId.get(id)?.short_code ?? id} ออก`} onClick={() => setIds(ids.filter((x) => x !== id))}>×</button>
          </li>
        ))}
      </ul>

      {ids.length < MAX_COMPARE && (
        <div className="picker">
          <label>
            <span>เพิ่มกองทุน</span>
            <input type="search" value={text} placeholder="พิมพ์ชื่อหรือรหัสกอง" onChange={(e) => setText(e.target.value)} />
          </label>
          {candidates.length > 0 && (
            <ul className="suggestions">
              {candidates.map((f) => (
                <li key={f.fund_id}>
                  <button type="button" onClick={() => { setIds([...ids, f.fund_id]); setText(""); }}>
                    <strong>{f.short_code}</strong> {f.name_th}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {ids.length < 2 ? (
        <p className="notice">เลือกอย่างน้อย 2 กอง (จากตารางกองทุน หรือช่องค้นหาด้านบน)</p>
      ) : (
        <>
          <fieldset className="segmented">
            <legend>ช่วงเวลา</legend>
            {RANGES.map((r) => (
              <button key={r} type="button" aria-pressed={range === r} onClick={() => setRange(r)}>{RANGE_LABEL[r]}</button>
            ))}
          </fieldset>
          {option ? <EChart option={option} height="min(60vh, 480px)" ariaLabel="กราฟเส้นผลตอบแทนสะสมของกองที่เลือก" />
            : <p className="notice">กำลังโหลด NAV…</p>}
          <CompareTable rows={ids.map((id) => byId.get(id)).filter((f): f is FundRow => !!f)} />
        </>
      )}
    </Status>
  );
}

function CompareTable({ rows }: { rows: FundRow[] }) {
  const lines: [string, (f: FundRow) => string, ((f: FundRow) => string)?][] = [
    ["บลจ.", (f) => f.amc_name_en ?? "–"],
    ["กลุ่ม", (f) => f.aimc_category_name_th ?? "–"],
    ["ความเสี่ยง", (f) => String(f.risk_level ?? "–")],
    ["ผลตอบแทน 1 ปี", (f) => pct(f.return_1y), (f) => signClass(f.return_1y)],
    ["ผลตอบแทน 3 ปี (ต่อปี)", (f) => pct(f.return_3y), (f) => signClass(f.return_3y)],
    ["ผลตอบแทน 5 ปี (ต่อปี)", (f) => pct(f.return_5y), (f) => signClass(f.return_5y)],
    ["ความผันผวน 1 ปี", (f) => pct(f.std_1y, false)],
    ["ค่าใช้จ่ายรวม", (f) => pct(f.fee_total_expense, false)],
  ];
  return (
    <div className="table-scroll">
      <table className="compare">
        <thead><tr><th scope="col"></th>{rows.map((f) => <th key={f.fund_id} scope="col">{f.short_code}</th>)}</tr></thead>
        <tbody>
          {lines.map(([label, get, cls]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              {rows.map((f) => <td key={f.fund_id} className={cls ? cls(f) : ""}>{get(f)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
