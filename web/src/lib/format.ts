import type { Num } from "../types/data";

const number2 = new Intl.NumberFormat("th-TH", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const number4 = new Intl.NumberFormat("th-TH", { minimumFractionDigits: 4, maximumFractionDigits: 4 });
const millions = new Intl.NumberFormat("th-TH", { maximumFractionDigits: 0 });

export const DASH = "–";

function ok(x: Num | undefined): x is number {
  return x !== null && x !== undefined && Number.isFinite(x);
}

/** +5.50% / −2.10% / – */
export function pct(x: Num | undefined, signed = true): string {
  if (!ok(x)) return DASH;
  const s = number2.format(Math.abs(x));
  if (!signed) return `${x < 0 ? "−" : ""}${s}%`;
  return `${x > 0 ? "+" : x < 0 ? "−" : ""}${s}%`;
}

export function num(x: Num | undefined, digits: 2 | 4 = 2): string {
  if (!ok(x)) return DASH;
  return (digits === 4 ? number4 : number2).format(x);
}

/** THB -> "1,234 ล้านบาท" */
export function millionBaht(x: Num | undefined): string {
  if (!ok(x)) return DASH;
  return `${millions.format(x / 1_000_000)} ล้านบาท`;
}

/** 2026-12-04 -> 4 ธ.ค. 2569 */
export function thaiDate(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00Z` : iso);
  if (Number.isNaN(d.getTime())) return DASH;
  return d.toLocaleDateString("th-TH", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Bangkok" });
}

/** ISO timestamp -> "8 ธ.ค. 2569 22:15 น." in Bangkok time */
export function thaiDateTime(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return DASH;
  const date = thaiDate(iso);
  const time = d.toLocaleTimeString("th-TH", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Bangkok" });
  return `${date} ${time} น.`;
}

export function signClass(x: Num | undefined): string {
  if (!ok(x) || x === 0) return "";
  return x > 0 ? "pos" : "neg";
}
