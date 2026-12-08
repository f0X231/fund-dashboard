import { describe, expect, it } from "vitest";
import { href, parseHash, type Route } from "./route";

describe("route", () => {
  it("parses pages", () => {
    expect(parseHash("")).toEqual({ page: "home" });
    expect(parseHash("#/risk")).toEqual({ page: "risk" });
    expect(parseHash("#/fund/F00000ABCD")).toEqual({ page: "fund", id: "F00000ABCD" });
    expect(parseHash("#/nope")).toEqual({ page: "home" });
  });
  it("dedupes and caps compare ids at 4", () => {
    expect(parseHash("#/compare?ids=A,B,A,C,D,E")).toEqual({ page: "compare", ids: ["A", "B", "C", "D"] });
  });
  it("round-trips", () => {
    const routes: Route[] = [{ page: "fund", id: "F1" }, { page: "compare", ids: ["A", "B"] }, { page: "risk" }];
    for (const r of routes) {
      expect(parseHash(href(r))).toEqual(r);
    }
  });
});
