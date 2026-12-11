import { describe, expect, it } from "vitest";
import { demoRun } from "@ses/api-client";
import { rankScenarios, scenarioRows, type RankRow } from "./ranking";

const rows: RankRow[] = [
  { i: 0, name: "10 EGP", intent: 12, proxy: 1.2, conf: "moderate" },
  { i: 1, name: "5 EGP", intent: 23, proxy: 1.15, conf: "moderate" },
  { i: 2, name: "Promo", intent: 23, proxy: 0.8, conf: "low" },
  { i: 3, name: "No data", intent: null, proxy: null, conf: "low" },
];

describe("rankScenarios", () => {
  it("sorts by revenue proxy when the card names it", () => {
    expect(rankScenarios(rows, "revenue_proxy").map((r) => r.i)).toEqual([0, 1, 2, 3]);
  });
  it("sorts by stated intent, ties in scenario order, nulls last", () => {
    expect(rankScenarios(rows, "stated_intent").map((r) => r.i)).toEqual([1, 2, 0, 3]);
  });
  it("does not mutate its input", () => {
    const copy = rows.map((r) => r.i);
    rankScenarios(rows, "revenue_proxy");
    expect(rows.map((r) => r.i)).toEqual(copy);
  });
  it("all equal: scenario order", () => {
    const eq = rows.slice(0, 3).map((r) => ({ ...r, intent: 10, proxy: 1 }));
    expect(rankScenarios(eq, "revenue_proxy").map((r) => r.i)).toEqual([0, 1, 2]);
  });
  it("free offer (price 0) ranks last on the proxy", () => {
    const r = [{ i: 0, name: "free", intent: 50, proxy: 0, conf: "low" }, { i: 1, name: "paid", intent: 10, proxy: 1, conf: "low" }];
    expect(rankScenarios(r, "revenue_proxy").map((x) => x.i)).toEqual([1, 0]);
  });
});

describe("scenarioRows", () => {
  it("computes the proxy from the demo run's stated intent and price paid", () => {
    const out = scenarioRows(demoRun);
    expect(out).toHaveLength(demoRun.variants.length);
    out.forEach((r, i) => {
      const v = demoRun.variants[i];
      const intent = v.summary.measures.stated_intent_pct.value;
      expect(r.intent).toBe(intent ?? null);
      if (intent != null) expect(r.proxy).toBe(Math.round((intent / 100) * v.brief.price * 100) / 100);
    });
  });
});
