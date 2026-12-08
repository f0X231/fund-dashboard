import { useMemo, useState } from "react";
import { EChart, type EChartsOption } from "../components/EChart";
import { Status } from "../components/Layout";
import { millionBaht, pct } from "../lib/format";
import { href } from "../lib/route";
import type { FundRow } from "../types/data";
import { useFunds } from "./Home";

type Horizon = "1y" | "3y" | "5y";
const HORIZON_LABEL: Record<Horizon, string> = { "1y": "1 ปี", "3y": "3 ปี (ต่อปี)", "5y": "5 ปี (ต่อปี)" };
const PALETTE = ["#2563eb", "#dc2626", "#16a34a", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#4b5563"];

interface Point {
  value: [number, number, number];
  id: string;
  code: string;
  name: string;
  size: number | null;
}

/** Bubble area ~ net assets; funds without size get a small fixed dot. */
export function bubbleSize(netAssets: number | null, maxAssets: number): number {
  if (!netAssets || netAssets <= 0 || maxAssets <= 0) return 5;
  return 5 + 35 * Math.sqrt(netAssets / maxAssets);
}

/** Value at quantile q (0..1) of an ascending-sorted array. */
export function quantile(sorted: number[], q: number): number {
  if (sorted.length === 0) return 0;
  const i = Math.min(sorted.length - 1, Math.max(0, Math.round(q * (sorted.length - 1))));
  return sorted[i] as number;
}

/** Axis bounds that keep the 1st-99th percentile in view, so one extreme fund does not squash the rest. */
export function robustBounds(values: number[], pad = 0.05): { min: number; max: number } {
  const s = [...values].sort((a, b) => a - b);
  const lo = quantile(s, 0.01);
  const hi = quantile(s, 0.99);
  const span = hi - lo || 1;
  return { min: lo - span * pad, max: hi + span * pad };
}

const esc = (t: string) => t.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

export function RiskReturn() {
  const funds = useFunds();
  const [horizon, setHorizon] = useState<Horizon>("1y");
  const [broad, setBroad] = useState("");

  const broads = useMemo(
    () => [...new Set(funds.rows.map((f) => f.aimc_broad_category_name_th).filter((x): x is string => !!x))].sort(),
    [funds.rows],
  );

  const { option, hidden } = useMemo(() => {
    const rKey = `return_${horizon}` as const;
    const sKey = `std_${horizon}` as const;
    const usable = funds.rows.filter(
      (f: FundRow) => f[rKey] !== null && f[sKey] !== null && (!broad || f.aimc_broad_category_name_th === broad),
    );
    const maxAssets = Math.max(0, ...usable.map((f) => f.net_assets ?? 0));
    const groups = new Map<string, Point[]>();
    for (const f of usable) {
      const g = f.aimc_broad_category_name_th ?? "อื่น ๆ";
      if (!groups.has(g)) groups.set(g, []);
      groups.get(g)!.push({
        value: [f[sKey] as number, f[rKey] as number, bubbleSize(f.net_assets, maxAssets)],
        id: f.fund_id,
        code: f.short_code ?? f.fund_id,
        name: f.name_th ?? "",
        size: f.net_assets,
      });
    }
    const xb = robustBounds(usable.map((f) => f[sKey] as number));
    const yb = robustBounds(usable.map((f) => f[rKey] as number));
    xb.min = Math.max(0, xb.min);
    const hidden = usable.filter((f) => {
      const x = f[sKey] as number;
      const y = f[rKey] as number;
      return x < xb.min || x > xb.max || y < yb.min || y > yb.max;
    }).length;
    const option: EChartsOption = {
      color: PALETTE,
      animation: false,
      legend: { type: "scroll", top: 0 },
      grid: { left: 56, right: 16, top: 40, bottom: 56 },
      tooltip: {
        trigger: "item",
        formatter: (p: { data: Point; seriesName: string }) =>
          `<strong>${esc(p.data.code)}</strong><br/>${esc(p.data.name)}<br/>${esc(p.seriesName)}` +
          `<br/>ผลตอบแทน: ${pct(p.data.value[1])}<br/>ความผันผวน: ${pct(p.data.value[0], false)}` +
          `<br/>ขนาดกอง: ${millionBaht(p.data.size)}<br/><em>คลิกเพื่อดูรายละเอียด</em>`,
      },
      xAxis: { name: `ความผันผวน (SD) ${HORIZON_LABEL[horizon]} %`, nameLocation: "middle", nameGap: 32,
        min: Math.floor(xb.min), max: Math.ceil(xb.max) },
      yAxis: { name: `ผลตอบแทน ${HORIZON_LABEL[horizon]} %`, nameLocation: "middle", nameGap: 40,
        min: Math.floor(yb.min), max: Math.ceil(yb.max) },
      dataZoom: [{ type: "inside", xAxisIndex: 0 }, { type: "inside", yAxisIndex: 0 }],
      series: [...groups.entries()].map(([name, data]) => ({
        name,
        type: "scatter",
        data,
        symbolSize: (v: number[]) => v[2],
        itemStyle: { opacity: 0.6 },
        emphasis: { focus: "self" },
        clip: true,
      })),
    };
    return { option, hidden };
  }, [funds.rows, horizon, broad]);

  return (
    <Status loading={funds.loading} error={funds.error}>
      <h1>ความเสี่ยงเทียบผลตอบแทน</h1>
      <p className="muted">แต่ละจุดคือหนึ่งกอง ขนาดจุดตามขนาดกอง (net assets) · คลิกจุดเพื่อดูรายละเอียดกอง · หมุนล้อเมาส์หรือถ่างนิ้วเพื่อซูม</p>
      <div className="filters">
        <fieldset className="segmented">
          <legend>ช่วงเวลา</legend>
          {(Object.keys(HORIZON_LABEL) as Horizon[]).map((h) => (
            <button key={h} type="button" aria-pressed={horizon === h} onClick={() => setHorizon(h)}>{HORIZON_LABEL[h]}</button>
          ))}
        </fieldset>
        <label>
          <span>ประเภท</span>
          <select value={broad} onChange={(e) => setBroad(e.target.value)}>
            <option value="">ทั้งหมด</option>
            {broads.map((b) => <option key={b}>{b}</option>)}
          </select>
        </label>
      </div>
      {hidden > 0 && <p className="muted small">ไม่แสดง {hidden} กองที่มีค่าสุดโต่ง (นอกช่วงเปอร์เซ็นไทล์ที่ 1–99) เพื่อให้อ่านกราฟง่ายขึ้น</p>}
      <EChart option={option} height="min(70vh, 640px)" ariaLabel="กราฟกระจายความผันผวนเทียบผลตอบแทนของกองทุน"
        onPointClick={(d) => {
          const id = (d as Point | undefined)?.id;
          if (id) window.location.hash = href({ page: "fund", id });
        }} />
    </Status>
  );
}
