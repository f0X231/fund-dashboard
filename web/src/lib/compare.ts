import { useSyncExternalStore } from "react";
import { MAX_COMPARE } from "./route";

// Funds picked for comparison, shared by the table, the detail page and the compare page.
const KEY = "fund-dashboard:compare";
const listeners = new Set<() => void>();
let current: string[] = load();

function load(): string[] {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(v) ? v.filter((x): x is string => typeof x === "string").slice(0, MAX_COMPARE) : [];
  } catch {
    return [];
  }
}

function set(ids: string[]) {
  current = [...new Set(ids)].slice(0, MAX_COMPARE);
  try {
    localStorage.setItem(KEY, JSON.stringify(current));
  } catch {
    // private mode: keep in memory only
  }
  listeners.forEach((l) => l());
}

export const compareStore = {
  get: () => current,
  toggle(id: string) {
    if (current.includes(id)) set(current.filter((x) => x !== id));
    else if (current.length < MAX_COMPARE) set([...current, id]);
  },
  replace: set,
  clear: () => set([]),
  subscribe(l: () => void) {
    listeners.add(l);
    return () => listeners.delete(l);
  },
};

export function useCompare(): string[] {
  return useSyncExternalStore(compareStore.subscribe, compareStore.get, compareStore.get);
}
