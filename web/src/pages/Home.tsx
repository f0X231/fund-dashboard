import { useMemo, useState } from "react";
import { Status } from "../components/Layout";
import { compareStore, useCompare } from "../lib/compare";
import { useData } from "../lib/data";
import { millionBaht, pct, signClass } from "../lib/format";
import {
  categoriesFor, EMPTY_QUERY, matches, sortFunds, toRows, type FundQuery, type Sort, type SortKey,
} from "../lib/funds";
import { href, MAX_COMPARE } from "../lib/route";
import type { Filters, FundRow, FundsTable } from "../types/data";

const PAGE_SIZE = 50;

const COLUMNS: { key: SortKey; label: string; numeric: boolean; className?: string }[] = [
  { key: "short_code", label: "กองทุน", numeric: false },
  { key: "risk_level", label: "ความเสี่ยง", numeric: true, className: "hide-sm" },
  { key: "return_1y", label: "1 ปี", numeric: true },
  { key: "return_3y", label: "3 ปี*", numeric: true },
  { key: "return_5y", label: "5 ปี*", numeric: true, className: "hide-sm" },
  { key: "std_1y", label: "ผันผวน 1 ปี", numeric: true, className: "hide-sm" },
  { key: "fee_management", label: "ค่าจัดการ", numeric: true, className: "hide-md" },
  { key: "fee_total_expense", label: "ค่าใช้จ่ายรวม", numeric: true, className: "hide-sm" },
  { key: "net_assets", label: "ขนาดกอง", numeric: true, className: "hide-md" },
];

export function useFunds() {
  const table = useData<FundsTable>("funds.json");
  const rows = useMemo(() => (table.data ? toRows(table.data) : []), [table.data]);
  return { ...table, rows };
}

export function Home() {
  const funds = useFunds();
  const filters = useData<Filters>("filters.json");
  const compare = useCompare();
  const [q, setQ] = useState<FundQuery>(EMPTY_QUERY);
  const [sort, setSort] = useState<Sort>({ key: "return_1y", dir: "desc" });
  const [page, setPage] = useState(0);

  const categories = useMemo(() => categoriesFor(funds.rows, q.broadCategory), [funds.rows, q.broadCategory]);
  const filtered = useMemo(() => sortFunds(funds.rows.filter((f) => matches(f, q)), sort), [funds.rows, q, sort]);
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const shown = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  const update = (patch: Partial<FundQuery>) => {
    setQ((old) => ({ ...old, ...patch }));
    setPage(0);
  };
  const toggleSort = (key: SortKey) => {
    setSort((s) => (s.key === key ? { key, dir: s.dir === "desc" ? "asc" : "desc" } : { key, dir: key === "short_code" ? "asc" : "desc" }));
    setPage(0);
  };

  return (
    <Status loading={funds.loading} error={funds.error}>
      <h1>ค้นหากองทุนรวม</h1>
      <form className="filters" role="search" onSubmit={(e) => e.preventDefault()}>
        <label className="grow">
          <span>ชื่อหรือรหัสกอง</span>
          <input type="search" value={q.text} placeholder="เช่น SET50, หุ้นเทคโนโลยี" onChange={(e) => update({ text: e.target.value })} />
        </label>
        <label>
          <span>ประเภท</span>
          <select value={q.broadCategory} onChange={(e) => update({ broadCategory: e.target.value, category: "" })}>
            <option value="">ทั้งหมด</option>
            {filters.data?.broad_categories.map((c) => <option key={c}>{c}</option>)}
          </select>
        </label>
        <label>
          <span>กลุ่ม (AIMC)</span>
          <select value={q.category} onChange={(e) => update({ category: e.target.value })}>
            <option value="">ทั้งหมด</option>
            {categories.map((c) => <option key={c}>{c}</option>)}
          </select>
        </label>
        <label>
          <span>บลจ.</span>
          <select value={q.amc} onChange={(e) => update({ amc: e.target.value })}>
            <option value="">ทั้งหมด</option>
            {filters.data?.amcs.map((c) => <option key={c}>{c}</option>)}
          </select>
        </label>
        <label>
          <span>ระดับความเสี่ยง</span>
          <select value={q.risk} onChange={(e) => update({ risk: e.target.value })}>
            <option value="">ทั้งหมด</option>
            {filters.data?.risk_levels.map((r) => <option key={r} value={String(r)}>{r}</option>)}
          </select>
        </label>
        <button type="button" className="secondary" onClick={() => update(EMPTY_QUERY)}>ล้างตัวกรอง</button>
      </form>

      <div className="table-meta">
        <span>พบ {filtered.length.toLocaleString("th-TH")} กอง</span>
        {compare.length > 0 && (
          <a className="button" href={href({ page: "compare", ids: compare })}>เทียบ {compare.length} กองที่เลือก →</a>
        )}
      </div>

      <div className="table-scroll">
        <table className="funds">
          <thead>
            <tr>
              <th scope="col" className="cmp"><span className="sr-only">เลือกเพื่อเทียบ</span></th>
              {COLUMNS.map((c) => (
                <th key={c.key} scope="col" className={[c.numeric ? "num" : "", c.className ?? ""].join(" ")}
                  aria-sort={sort.key === c.key ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}>
                  <button type="button" onClick={() => toggleSort(c.key)}>
                    {c.label}{sort.key === c.key ? (sort.dir === "asc" ? " ▲" : " ▼") : ""}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((f) => <Row key={f.fund_id} f={f} selected={compare.includes(f.fund_id)} full={compare.length >= MAX_COMPARE} />)}
            {shown.length === 0 && (
              <tr><td colSpan={COLUMNS.length + 1} className="empty">ไม่พบกองทุนตามเงื่อนไข</td></tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="muted small">* ผลตอบแทน 3 และ 5 ปีเป็นผลตอบแทนเฉลี่ยต่อปี · ค่าธรรมเนียมเป็น % ต่อปีที่เรียกเก็บจริง · ขนาดกองหน่วยล้านบาท</p>

      <nav className="pager" aria-label="เลือกหน้า">
        <button type="button" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>← ก่อนหน้า</button>
        <span>หน้า {page + 1} / {pages}</span>
        <button type="button" disabled={page >= pages - 1} onClick={() => setPage((p) => p + 1)}>ถัดไป →</button>
      </nav>
    </Status>
  );
}

function Row({ f, selected, full }: { f: FundRow; selected: boolean; full: boolean }) {
  const disabled = !f.has_nav || (full && !selected);
  return (
    <tr>
      <td className="cmp">
        <input type="checkbox" checked={selected} disabled={disabled}
          aria-label={`เลือก ${f.short_code ?? f.fund_id} เพื่อเทียบ`}
          title={!f.has_nav ? "ยังไม่มีข้อมูล NAV" : full && !selected ? `เลือกได้สูงสุด ${MAX_COMPARE} กอง` : "เลือกเพื่อเทียบ"}
          onChange={() => compareStore.toggle(f.fund_id)} />
      </td>
      <td className="fund-cell">
        <a href={href({ page: "fund", id: f.fund_id })}>
          <strong>{f.short_code ?? f.fund_id}</strong>
          <span>{f.name_th}</span>
          <small>{[f.amc_name_en, f.aimc_category_name_th].filter(Boolean).join(" · ")}</small>
        </a>
      </td>
      <td className="num hide-sm">{f.risk_level ?? "–"}</td>
      <td className={`num ${signClass(f.return_1y)}`}>{pct(f.return_1y)}</td>
      <td className={`num ${signClass(f.return_3y)}`}>{pct(f.return_3y)}</td>
      <td className={`num hide-sm ${signClass(f.return_5y)}`}>{pct(f.return_5y)}</td>
      <td className="num hide-sm">{pct(f.std_1y, false)}</td>
      <td className="num hide-md">{pct(f.fee_management, false)}</td>
      <td className="num hide-sm">{pct(f.fee_total_expense, false)}</td>
      <td className="num hide-md">{millionBaht(f.net_assets).replace(" ล้านบาท", "")}</td>
    </tr>
  );
}
