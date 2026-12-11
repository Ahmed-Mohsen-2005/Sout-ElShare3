import type { Run } from "@ses/api-client";

// Business Intelligence scenario ranking (#106): sorted by the metric the card names.
export type RankMetric = "stated_intent" | "revenue_proxy";
export interface RankRow { i: number; name: string; intent: number | null; proxy: number | null; conf: string }

export const PROXY_METHOD = "revenue proxy = simulated stated intent × price paid (EGP per person reached); ignores cost and conversion";

const round2 = (n: number) => Math.round(n * 100) / 100;

/** One row per scenario: stated intent (derived by the run) and the revenue proxy computed from it and the price paid. */
export function scenarioRows(run: Run): RankRow[] {
  return run.variants.map((x, i) => {
    const intent = x.summary.measures.stated_intent_pct.value ?? null;
    // brief.price is already the price paid after any discount: do not re-apply discount_pct.
    return { i, name: x.brief.scenario_name, intent, proxy: intent === null ? null : round2((intent / 100) * x.brief.price), conf: x.summary.confidence.label };
  });
}

/** Descending by the chosen metric; nulls last; ties by stated intent, then scenario order (baseline first). */
export function rankScenarios(rows: RankRow[], metric: RankMetric): RankRow[] {
  const key = (r: RankRow) => (metric === "stated_intent" ? r.intent : r.proxy);
  const desc = (a: number | null, b: number | null) => (a === null ? (b === null ? 0 : 1) : b === null ? -1 : b - a);
  return [...rows].sort((a, b) => desc(key(a), key(b)) || desc(a.intent, b.intent) || a.i - b.i);
}
