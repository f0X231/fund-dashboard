import type { EChartsOption } from "../components/EChart";
import { num } from "../lib/format";
import type { Indicators } from "../lib/indicators";
import type { NavSeries } from "../lib/nav";
import type { Num } from "../types/data";

export const EMA_KEYS = ["EMA20", "EMA50", "EMA90", "EMA200"] as const;
export type EmaKey = (typeof EMA_KEYS)[number];

export interface Overlays {
  ema: Record<EmaKey, boolean>;
  bollinger: boolean;
}

const EMA_COLOR: Record<EmaKey, string> = { EMA20: "#f59e0b", EMA50: "#10b981", EMA90: "#8b5cf6", EMA200: "#ef4444" };
const MAIN_H = 300;
const SUB_H = 90;
const GAP = 36;

/**
 * Build the multi-panel option for nav[from..]: NAV + overlays, then MACD, RSI, Stochastic panels.
 * `ind` is computeIndicators(nav.values) over the full history, so EMA200 etc. are warmed up
 * before the visible range starts.
 */
export function navChartOption(nav: NavSeries, ind: Indicators, from: number, overlays: Overlays): EChartsOption {
  const dates = nav.dates.slice(from);
  const cut = (a: Num[]) => a.slice(from);
  const tops = [8, 8 + MAIN_H + GAP, 8 + MAIN_H + GAP + SUB_H + GAP, 8 + MAIN_H + GAP + 2 * (SUB_H + GAP)];
  const panels = [0, 1, 2, 3];
  const line = (name: string, data: Num[], xi: number, color: string, extra: object = {}) => ({
    name, type: "line", data, xAxisIndex: xi, yAxisIndex: xi, showSymbol: false, connectNulls: false,
    lineStyle: { width: 1.2, color }, itemStyle: { color }, ...extra,
  });

  const series: object[] = [line("NAV", cut(nav.values), 0, "#1d4ed8", { lineStyle: { width: 2, color: "#1d4ed8" } })];
  for (const k of EMA_KEYS) if (overlays.ema[k]) series.push(line(k, cut(ind[k]), 0, EMA_COLOR[k]));
  if (overlays.bollinger) {
    const dashed = { lineStyle: { width: 1, type: "dashed", color: "#64748b" } };
    series.push(line("Bollinger บน", cut(ind.Bollinger_Upper), 0, "#64748b", dashed));
    series.push(line("Bollinger กลาง", cut(ind.Bollinger_Mid), 0, "#94a3b8", { lineStyle: { width: 1, color: "#94a3b8" } }));
    series.push(line("Bollinger ล่าง", cut(ind.Bollinger_Lower), 0, "#64748b", dashed));
  }
  const hist = cut(ind.MACD_Histogram);
  series.push({
    name: "MACD Histogram", type: "bar", xAxisIndex: 1, yAxisIndex: 1, barWidth: "60%",
    data: hist.map((v) => (v === null ? null : { value: v, itemStyle: { color: v >= 0 ? "#16a34a" : "#dc2626" } })),
  });
  series.push(line("MACD", cut(ind.MACD), 1, "#2563eb"));
  series.push(line("Signal", cut(ind.MACD_Signal), 1, "#f59e0b"));
  const levels = (lo: number, hi: number) => ({
    silent: true, symbol: "none", label: { show: false },
    lineStyle: { type: "dotted", color: "#94a3b8" }, data: [{ yAxis: lo }, { yAxis: hi }],
  });
  series.push(line("RSI 14", cut(ind.RSI14), 2, "#7c3aed", { markLine: levels(30, 70) }));
  series.push(line("RSI Signal", cut(ind.RSI_Signal), 2, "#f59e0b"));
  series.push(line("%K", cut(ind["%K"]), 3, "#0891b2", { markLine: levels(20, 80) }));
  series.push(line("%D", cut(ind["%D"]), 3, "#db2777"));

  const titles = ["", "MACD (12, 26, 9)", "RSI (14)", "Stochastic (14, 3)"];
  return {
    animation: false,
    legend: { show: false },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "cross" },
      valueFormatter: (v: unknown) => (typeof v === "number" ? num(v, 4) : "–"),
    },
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    title: titles.map((text, i) => ({
      text, top: (tops[i] as number) - 22, left: 8, textStyle: { fontSize: 12, fontWeight: "normal", color: "#475569" },
    })),
    grid: panels.map((i) => ({ left: 56, right: 16, top: tops[i], height: i === 0 ? MAIN_H : SUB_H })),
    xAxis: panels.map((i) => ({
      type: "category", data: dates, gridIndex: i, boundaryGap: false,
      axisLabel: { show: i === 3, hideOverlap: true }, axisTick: { show: false },
    })),
    yAxis: panels.map((i) => ({
      type: "value", gridIndex: i, scale: i !== 2 && i !== 3, splitNumber: i === 0 ? 5 : 2,
      min: i === 2 || i === 3 ? 0 : undefined, max: i === 2 || i === 3 ? 100 : undefined,
      axisLabel: { fontSize: 10 },
    })),
    dataZoom: [{ type: "inside", xAxisIndex: panels }],
    series,
  };
}

export const NAV_CHART_HEIGHT = 8 + MAIN_H + 3 * (GAP + SUB_H) + 40;
