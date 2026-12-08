import { describe, expect, it } from "vitest";
import { robustBounds } from "../pages/RiskReturn";

describe("robustBounds", () => {
  it("ignores a single extreme value", () => {
    const vals = [...Array.from({ length: 200 }, (_, i) => i % 40), 350];
    const b = robustBounds(vals);
    expect(b.max).toBeLessThan(60);
    expect(b.min).toBeLessThan(1);
  });
});
