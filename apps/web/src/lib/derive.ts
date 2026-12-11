import type { Decision, HerdingRound, Reaction, Run, SegmentRow, Variant } from "@ses/api-client";

export const pct = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${v}`);

/** Index of the scenario with the highest stated intent (the API's own ranking measure). */
export function bestVariant(run: Run) {
  let best = 0;
  run.variants.forEach((v, i) => {
    if ((v.summary.measures.stated_intent_pct.value ?? 0) > (run.variants[best].summary.measures.stated_intent_pct.value ?? 0)) best = i;
  });
  return best;
}

/** Share (%) of agents in each decision state at round r. */
export function roundMix(v: Variant, r: number): Record<Decision, number> {
  const rows = Object.values(v.rounds[r] ?? {});
  const n = rows.length || 1;
  const c = { interested: 0, maybe: 0, no: 0 } as Record<Decision, number>;
  rows.forEach((x) => (c[x.decision] += 1));
  return { interested: Math.round((100 * c.interested) / n), maybe: Math.round((100 * c.maybe) / n), no: Math.round((100 * c.no) / n) };
}

export function personaMap(run: Run) {
  return Object.fromEntries(run.personas.map((p) => [p.id, p]));
}

export const egp = (x: number) => `${x.toLocaleString("en-US", { maximumFractionDigits: 1 })} EGP`;

// Interest and stated intent stay separate (#104). The legacy field interested_pct means stated intent (intent >= 4).

/** Stated intent per round: stated_intent_pct, else the legacy interested_pct (same measure). */
export const statedIntentSeries = (rounds: HerdingRound[]): number[] => rounds.map((h) => h.stated_intent_pct ?? h.interested_pct);

/** Interest per round, only when every round records it; null otherwise (no partial line). */
export function interestSeries(rounds: HerdingRound[]): number[] | null {
  if (!rounds.length || rounds.some((h) => typeof h.interest_pct !== "number")) return null;
  return rounds.map((h) => h.interest_pct as number);
}

/** Stated intent in a segment row. */
export const segStated = (r: SegmentRow): number => r.stated_intent_pct ?? r.interested_pct;

/** Is this agent interested? Mirrors analysis.interested_in_offer: interest score >= 0.5 when recorded, else intent >= 3. */
export const interestOf = (r: Reaction): boolean => (r.scores?.interest != null ? r.scores.interest >= 0.5 : r.intent >= 3);
