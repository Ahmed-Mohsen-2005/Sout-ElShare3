"use client";
import { useEffect, useState } from "react";

// Workspace preferences kept in this browser (no account system yet; M1-12 adds server-side settings).
export type Prefs = { engine: "rules" | "auto"; seed: number; replaySpeed: number; showMethod: boolean };
export const DEFAULT_PREFS: Prefs = { engine: "rules", seed: 7, replaySpeed: 80, showMethod: true };
const KEY = "ses-prefs";

export function readPrefs(): Prefs {
  if (typeof window === "undefined") return DEFAULT_PREFS;
  try { return { ...DEFAULT_PREFS, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") }; } catch { return DEFAULT_PREFS; }
}

export function usePrefs() {
  const [prefs, set] = useState<Prefs>(DEFAULT_PREFS);
  useEffect(() => { set(readPrefs()); }, []); // eslint-disable-line react-hooks/set-state-in-effect -- storage is read after mount on purpose: reading it during render would not match the static HTML (hydration)
  const update = (p: Partial<Prefs>) => set((cur) => { const n = { ...cur, ...p }; localStorage.setItem(KEY, JSON.stringify(n)); return n; });
  return { prefs, update, reset: () => { localStorage.removeItem(KEY); set(DEFAULT_PREFS); } };
}
