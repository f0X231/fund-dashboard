import { useEffect, useState } from "react";

// Hash routing: GitHub Pages cannot rewrite unknown paths to index.html.
//   #/                  fund table
//   #/risk              risk vs return scatter
//   #/fund/F00000XXXX   fund detail
//   #/compare?ids=A,B   compare 2-4 funds

export type Route =
  | { page: "home" }
  | { page: "risk" }
  | { page: "fund"; id: string }
  | { page: "compare"; ids: string[] };

export const MAX_COMPARE = 4;

export function parseHash(hash: string): Route {
  const h = hash.replace(/^#/, "");
  const [path = "", query = ""] = h.split("?");
  const parts = path.split("/").filter(Boolean);
  if (parts[0] === "fund" && parts[1]) return { page: "fund", id: decodeURIComponent(parts[1]) };
  if (parts[0] === "risk") return { page: "risk" };
  if (parts[0] === "compare") {
    const ids = (new URLSearchParams(query).get("ids") ?? "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    return { page: "compare", ids: [...new Set(ids)].slice(0, MAX_COMPARE) };
  }
  return { page: "home" };
}

export function href(route: Route): string {
  switch (route.page) {
    case "fund":
      return `#/fund/${encodeURIComponent(route.id)}`;
    case "risk":
      return "#/risk";
    case "compare":
      return route.ids.length ? `#/compare?ids=${route.ids.map(encodeURIComponent).join(",")}` : "#/compare";
    default:
      return "#/";
  }
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseHash(window.location.hash));
  useEffect(() => {
    const on = () => {
      setRoute(parseHash(window.location.hash));
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}
