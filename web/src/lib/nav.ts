import { INDICATOR_KEYS, type IndicatorKey, type NavFile, type Num } from "../types/data";

export interface NavSeries {
  dates: string[]; // YYYY-MM-DD
  values: Num[];
  /** full-length arrays, null before nav.ind_from */
  ind: Record<IndicatorKey, Num[]>;
}

const DAY_MS = 86_400_000;

export function addDays(iso: string, days: number): string {
  const t = Date.parse(`${iso}T00:00:00Z`) + days * DAY_MS;
  return new Date(t).toISOString().slice(0, 10);
}

/** Expand the delta-encoded dates and pad indicator arrays to the full length. */
export function decodeNav(file: NavFile): NavSeries {
  const n = file.v.length;
  const dates: string[] = new Array(n);
  let t = Date.parse(`${file.t0}T00:00:00Z`);
  for (let i = 0; i < n; i++) {
    t += (file.dt[i] ?? 0) * DAY_MS;
    dates[i] = new Date(t).toISOString().slice(0, 10);
  }
  const ind = {} as Record<IndicatorKey, Num[]>;
  for (const key of INDICATOR_KEYS) {
    const src = file.ind[key] ?? [];
    const out: Num[] = new Array(n).fill(null);
    for (let i = 0; i < src.length && file.ind_from + i < n; i++) out[file.ind_from + i] = src[i] ?? null;
    ind[key] = out;
  }
  return { dates, values: file.v, ind };
}

export const RANGES = ["1M", "3M", "6M", "1Y", "3Y", "ALL"] as const;
export type Range = (typeof RANGES)[number];

export const RANGE_LABEL: Record<Range, string> = {
  "1M": "1 เดือน", "3M": "3 เดือน", "6M": "6 เดือน", "1Y": "1 ปี", "3Y": "3 ปี", ALL: "ทั้งหมด",
};

/** First date of the range, counted back from `last` (calendar months/years). */
export function rangeStart(last: string, range: Range): string | null {
  if (range === "ALL") return null;
  const d = new Date(`${last}T00:00:00Z`);
  const months = { "1M": 1, "3M": 3, "6M": 6, "1Y": 12, "3Y": 36 }[range];
  d.setUTCMonth(d.getUTCMonth() - months);
  return d.toISOString().slice(0, 10);
}

/** Index of the first date >= start (0 when start is null). */
export function startIndex(dates: string[], start: string | null): number {
  if (!start) return 0;
  let lo = 0;
  let hi = dates.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if ((dates[mid] as string) < start) lo = mid + 1;
    else hi = mid;
  }
  return Math.min(lo, Math.max(0, dates.length - 1));
}

/**
 * Cumulative return in percent from the first non-null value at or after `start`.
 * Returns [date, pct] pairs; null values are skipped.
 */
export function cumulativeReturn(dates: string[], values: Num[], start: string | null): [string, number][] {
  const out: [string, number][] = [];
  let base: number | null = null;
  for (let i = startIndex(dates, start); i < dates.length; i++) {
    const v = values[i];
    if (v === null || v === undefined || !Number.isFinite(v)) continue;
    if (base === null) {
      if (v <= 0) continue;
      base = v;
    }
    out.push([dates[i] as string, ((v / base) - 1) * 100]);
  }
  return out;
}

/** Latest of the first dates, so every compared fund has data from the common start. */
export function commonStart(series: NavSeries[], start: string | null): string | null {
  let s = start;
  for (const nav of series) {
    const first = nav.dates[0];
    if (first && (s === null || first > s)) s = first;
  }
  return s;
}
