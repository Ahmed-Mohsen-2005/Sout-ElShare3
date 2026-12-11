import { describe, expect, it } from "vitest";
import { demoRun, type HerdingRound, type Reaction } from "@ses/api-client";
import { interestOf, interestSeries, segStated, statedIntentSeries } from "./derive";

const legacy: HerdingRound[] = [
  { round: 1, intent_std: 1, raw_std: 1, interested_pct: 12 },
  { round: 2, intent_std: 1, raw_std: 1, interested_pct: 8 },
];

describe("interest vs stated intent helpers (#104)", () => {
  it("stated intent falls back to the legacy field, which means intent >= 4", () => {
    expect(statedIntentSeries(legacy)).toEqual([12, 8]);
    expect(statedIntentSeries(legacy.map((h) => ({ ...h, stated_intent_pct: h.interested_pct + 0.5 })))).toEqual([12.5, 8.5]);
  });
  it("interest series only when every round records it", () => {
    expect(interestSeries(legacy)).toBeNull();
    expect(interestSeries([{ ...legacy[0], interest_pct: 40 }, { ...legacy[1], interest_pct: null }])).toBeNull();
    expect(interestSeries(legacy.map((h, i) => ({ ...h, interest_pct: 40 + i })))).toEqual([40, 41]);
  });
  it("the cached demo run has no per-round interest: no line is drawn", () => {
    expect(interestSeries(demoRun.variants[0].summary.herding.per_round)).toBeNull();
  });
  it("segment stated intent", () => {
    expect(segStated({ segment: "a", n: 5, interested_pct: 20, avg_intent: 3 })).toBe(20);
    expect(segStated({ segment: "a", n: 5, interested_pct: 20, stated_intent_pct: 21, avg_intent: 3 })).toBe(21);
  });
  it("interestOf mirrors the engine: score >= 0.5 when recorded, else intent >= 3", () => {
    const r = { intent: 3 } as Reaction;
    expect(interestOf(r)).toBe(true);
    expect(interestOf({ ...r, scores: { interest: 0.4 } })).toBe(false);
    expect(interestOf({ ...r, intent: 2, scores: { interest: 0.7 } })).toBe(true);
    expect(interestOf({ ...r, scores: { interest: null } })).toBe(true);
  });
});
