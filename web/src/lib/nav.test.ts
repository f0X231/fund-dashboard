import { describe, expect, it } from "vitest";
import { INDICATOR_KEYS, type NavFile } from "../types/data";
import { addDays, commonStart, cumulativeReturn, decodeNav, rangeStart, startIndex } from "./nav";

function file(): NavFile {
  const ind = Object.fromEntries(INDICATOR_KEYS.map((k) => [k, [1, 2]])) as NavFile["ind"];
  return { fund_id: "F1", t0: "2026-01-30", dt: [0, 1, 3, 1], v: [10, 11, null, 12], ind_from: 2, ind };
}

describe("decodeNav", () => {
  it("expands delta dates and pads indicators", () => {
    const nav = decodeNav(file());
    expect(nav.dates).toEqual(["2026-01-30", "2026-01-31", "2026-02-03", "2026-02-04"]);
    expect(nav.values).toEqual([10, 11, null, 12]);
    expect(nav.ind.EMA20).toEqual([null, null, 1, 2]);
  });
});

describe("ranges", () => {
  it("adds days across month ends", () => expect(addDays("2026-02-28", 1)).toBe("2026-03-01"));
  it("counts back calendar months", () => {
    expect(rangeStart("2026-12-04", "1M")).toBe("2026-11-04");
    expect(rangeStart("2026-12-04", "3Y")).toBe("2023-12-04");
    expect(rangeStart("2026-12-04", "ALL")).toBeNull();
  });
  it("finds the first date at or after start", () => {
    const d = ["2026-01-01", "2026-01-05", "2026-01-10"];
    expect(startIndex(d, null)).toBe(0);
    expect(startIndex(d, "2026-01-02")).toBe(1);
    expect(startIndex(d, "2026-01-05")).toBe(1);
    expect(startIndex(d, "2027-01-01")).toBe(2);
    expect(startIndex([], "2026-01-01")).toBe(0);
  });
});

describe("cumulativeReturn", () => {
  it("starts at 0% from the first valid value and skips nulls", () => {
    const r = cumulativeReturn(["a", "b", "c", "d"], [null, 10, null, 12], null);
    expect(r).toEqual([["b", 0], ["d", expect.closeTo(20, 10)]]);
  });
  it("uses the latest first date as the common start", () => {
    const a = decodeNav(file());
    const b = { ...a, dates: ["2026-02-01", "2026-02-03"] };
    expect(commonStart([a, b], "2026-01-01")).toBe("2026-02-01");
    expect(commonStart([a, b], "2026-02-02")).toBe("2026-02-02");
  });
});
