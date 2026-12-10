import type { Decision, Run, Variant } from "@ses/api-client";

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
