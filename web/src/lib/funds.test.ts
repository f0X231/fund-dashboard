import { describe, expect, it } from "vitest";
import type { FundRow, FundsTable } from "../types/data";
import { categoriesFor, EMPTY_QUERY, matches, sortFunds, toRows } from "./funds";

const table: FundsTable = {
  columns: ["fund_id", "short_code", "name_th", "amc_name_en", "aimc_broad_category_name_th", "aimc_category_name_th", "risk_level", "return_1y", "has_nav"],
  rows: [
    ["F1", "KT-GOLD", "กองทุนทองคำ", "KTAM", "สินค้าโภคภัณฑ์", "Commodities Precious Metals", 8, 20.5, true],
    ["F2", "SCBSET", "กองทุนหุ้นไทย", "SCBAM", "หุ้น", "Equity Large Cap", 6, null, false],
    ["F3", "KFSDIV", "กองทุนปันผล", "KSAM", "หุ้น", "Equity General", 6, -3.2, true],
  ],
};
const rows = toRows(table);

describe("funds", () => {
  it("maps columns to objects", () => {
    expect(rows[0]?.short_code).toBe("KT-GOLD");
    expect(rows[1]?.has_nav).toBe(false);
  });
  it("filters by text words and dropdowns", () => {
    const ids = (q: Partial<typeof EMPTY_QUERY>) => rows.filter((f) => matches(f, { ...EMPTY_QUERY, ...q })).map((f) => f.fund_id);
    expect(ids({ text: "kt gold" })).toEqual(["F1"]);
    expect(ids({ text: "หุ้น" })).toEqual(["F2"]);
    expect(ids({ broadCategory: "หุ้น", risk: "6" })).toEqual(["F2", "F3"]);
    expect(ids({ amc: "KSAM" })).toEqual(["F3"]);
  });
  it("sorts with nulls last in both directions", () => {
    const by = (dir: "asc" | "desc") => sortFunds(rows, { key: "return_1y", dir }).map((f: FundRow) => f.fund_id);
    expect(by("desc")).toEqual(["F1", "F3", "F2"]);
    expect(by("asc")).toEqual(["F3", "F1", "F2"]);
  });
  it("lists categories of a broad category", () => {
    expect(categoriesFor(rows, "หุ้น")).toHaveLength(2);
    expect(categoriesFor(rows, "")).toHaveLength(3);
  });
});
