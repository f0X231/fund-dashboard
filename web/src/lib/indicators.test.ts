import { describe, expect, it } from "vitest";
import type { Num } from "../types/data";
import fixture from "./__fixtures__/indicators.json";
import { computeIndicators, INDICATOR_KEYS } from "./indicators";

// Reference values from scraper/indicators.py (scripts/make_indicator_fixture.py), computed from
// the same rounded `v` the browser receives. Every indicator, every row, |diff| <= 1e-9.
const TOL = 1e-9;

interface Case {
  name: string;
  label: string;
  v: Num[];
  expected: Record<string, Num[]>;
}

const cases = (fixture as { cases: Case[] }).cases;

describe("computeIndicators matches Python", () => {
  it("has the cases we expect", () => {
    expect(cases.map((c) => c.name)).toEqual(["F00002KM1P", "F00000X1H8", "F000014FVD", "synthetic"]);
  });

  for (const c of cases) {
    it(`${c.name}: ${c.label}`, () => {
      const got = computeIndicators(c.v);
      for (const key of INDICATOR_KEYS) {
        const want = c.expected[key] as Num[];
        const have = got[key];
        expect(have.length, key).toBe(c.v.length);
        let worst = 0;
        for (let i = 0; i < want.length; i++) {
          const w = want[i] ?? null;
          const h = have[i] ?? null;
          if (w === null || h === null) {
            if (w !== h) throw new Error(`${c.name} ${key}[${i}]: expected ${w}, got ${h}`);
            continue;
          }
          const diff = Math.abs(w - h);
          if (diff > TOL) throw new Error(`${c.name} ${key}[${i}]: expected ${w}, got ${h} (diff ${diff})`);
          worst = Math.max(worst, diff);
        }
        expect(worst, key).toBeLessThanOrEqual(TOL);
      }
    });
  }
});

describe("computeIndicators edge cases", () => {
  it("handles an empty series", () => {
    const got = computeIndicators([]);
    for (const key of INDICATOR_KEYS) expect(got[key]).toEqual([]);
  });

  it("gives no RSI or %K on flat prices and no Bollinger width on one value", () => {
    const got = computeIndicators([10, 10, 10]);
    expect(got.RSI14).toEqual([null, null, null]);
    expect(got["%K"]).toEqual([null, null, null]);
    expect(got.Bollinger_Upper[0]).toBeNull(); // std of one value (ddof=1) is undefined
    expect(got.Bollinger_Upper[2]).toBe(10);
    expect(got.EMA200).toEqual([10, 10, 10]);
  });
});
