import { describe, expect, it } from "vitest";
import { millionBaht, pct, signClass, thaiDate } from "./format";

describe("format", () => {
  it("formats percents with sign and dash for missing", () => {
    expect(pct(5.5)).toBe("+5.50%");
    expect(pct(-2.1)).toBe("−2.10%");
    expect(pct(1.25, false)).toBe("1.25%");
    expect(pct(null)).toBe("–");
    expect(pct(Number.NaN)).toBe("–");
  });
  it("shows net assets in million baht", () => expect(millionBaht(1_234_000_000)).toBe("1,234 ล้านบาท"));
  it("shows Thai Buddhist-era dates", () => {
    expect(thaiDate("2026-12-04")).toContain("2569");
    expect(thaiDate(null)).toBe("–");
  });
  it("gives sign classes", () => {
    expect(signClass(1)).toBe("pos");
    expect(signClass(-1)).toBe("neg");
    expect(signClass(0)).toBe("");
  });
});
