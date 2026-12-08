import type { FundRow, FundsTable } from "../types/data";

/** funds.json {columns, rows} -> objects */
export function toRows(table: FundsTable): FundRow[] {
  const cols = table.columns;
  return table.rows.map((r) => {
    const o: Record<string, unknown> = {};
    for (let i = 0; i < cols.length; i++) o[cols[i] as string] = r[i] ?? null;
    o.has_nav = o.has_nav === true;
    return o as unknown as FundRow;
  });
}

export interface FundQuery {
  text: string;
  broadCategory: string;
  category: string;
  amc: string;
  risk: string; // "" or a level
}

export const EMPTY_QUERY: FundQuery = { text: "", broadCategory: "", category: "", amc: "", risk: "" };

function norm(s: string): string {
  return s.normalize("NFC").toLowerCase().trim();
}

export function matches(f: FundRow, q: FundQuery): boolean {
  if (q.broadCategory && f.aimc_broad_category_name_th !== q.broadCategory) return false;
  if (q.category && f.aimc_category_name_th !== q.category) return false;
  if (q.amc && f.amc_name_en !== q.amc) return false;
  if (q.risk && String(f.risk_level ?? "") !== q.risk) return false;
  const t = norm(q.text);
  if (t) {
    const hay = norm(`${f.short_code ?? ""} ${f.name_th ?? ""} ${f.amc_name_en ?? ""}`);
    if (!t.split(/\s+/).every((w) => hay.includes(w))) return false;
  }
  return true;
}

export type SortKey =
  | "short_code" | "return_1y" | "return_3y" | "return_5y" | "std_1y"
  | "fee_management" | "fee_total_expense" | "net_assets" | "risk_level";

export interface Sort {
  key: SortKey;
  dir: "asc" | "desc";
}

/** Sort with nulls always last, whatever the direction. */
export function sortFunds(funds: FundRow[], sort: Sort): FundRow[] {
  const sign = sort.dir === "asc" ? 1 : -1;
  return [...funds].sort((a, b) => {
    const x = a[sort.key];
    const y = b[sort.key];
    const xn = x === null || x === undefined;
    const yn = y === null || y === undefined;
    if (xn || yn) return xn === yn ? a.fund_id.localeCompare(b.fund_id) : xn ? 1 : -1;
    if (typeof x === "string" && typeof y === "string") return sign * x.localeCompare(y, "th");
    return sign * ((x as number) - (y as number)) || a.fund_id.localeCompare(b.fund_id);
  });
}

/** Categories that belong to the selected broad category (for the dependent dropdown). */
export function categoriesFor(funds: FundRow[], broad: string): string[] {
  const set = new Set<string>();
  for (const f of funds) {
    if (f.aimc_category_name_th && (!broad || f.aimc_broad_category_name_th === broad)) set.add(f.aimc_category_name_th);
  }
  return [...set].sort((a, b) => a.localeCompare(b, "th"));
}
