"use client";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Globe2 } from "lucide-react";
import type { Futures } from "@ses/api-client";
import { Badge, Btn, Card, Prov } from "@/components/ui";
import { api } from "@/lib/api";
import { useRunId, useV1Run } from "@/lib/run";

// Parallel Egypt (M4-14, blueprint 7.9, engine M3-12): the selected run's own population under hypothetical
// market conditions. Every row is "hypothetical, not a forecast"; the observed data behind the population
// does not change.
const OPTIONS = [
  ["higher_price_pressure", "Higher price pressure"], ["lower_purchasing_power", "Lower purchasing power"],
  ["competitor_promotion", "Competitor promotion"], ["better_delivery", "Better delivery availability"],
  ["positioning", "Different positioning"],
] as const;

export function ParallelEgypt() {
  const { runId } = useRunId();
  const v1 = useV1Run();
  const [chosen, setChosen] = useState<string[]>(OPTIONS.map(([k]) => k));
  const run = useMutation<Futures>({ mutationFn: () => api.v1.futures(v1.data!.id, { futures: chosen, repeats: 2, sensitivity: true }) });
  const unavailable = api.isOffline ? "The API is offline." : runId === null ? "The cached demo run has no stored v1 run; run a study in Live Run first."
    : !v1.isLoading && !v1.data ? "This run was made before API v1; run the study again from Live Run." : null;
  const r = run.data;
  return (
    <Card className="mt-4" title={<span className="flex items-center gap-2"><Globe2 size={16} />Parallel Egypt: alternate futures</span>}
      sub="The same simulated households and random draws under what-if market conditions. Hypothetical, not a forecast."
      right={<Badge tone="amber">hypothetical, not a forecast</Badge>}>
      {unavailable ? <p className="text-sm text-muted">{unavailable}</p> : (
        <>
          <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
            {OPTIONS.map(([k, label]) => (
              <label key={k} className="flex items-center gap-1.5">
                <input type="checkbox" checked={chosen.includes(k)}
                  onChange={(e) => setChosen(e.target.checked ? [...chosen, k] : chosen.filter((x) => x !== k))} />{label}
              </label>))}
            <Btn disabled={!chosen.length || run.isPending || v1.isLoading} onClick={() => run.mutate()}>{run.isPending ? "Running futures…" : "Run futures"}</Btn>
          </div>
          {run.error && <p className="text-sm text-no">{String((run.error as Error).message)}</p>}
          {r && (
            <>
              <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="text-xs text-muted"><th className="text-start">Future</th><th className="text-start">What changes (assumptions)</th>
                  <th className="text-end">Stated intent</th><th className="text-end">vs today</th><th className="text-start ps-3">Top objection</th><th className="text-start ps-3">Sensitivity</th></tr></thead>
                <tbody>{r.futures.map((f) => (
                  <tr key={f.future} className="border-t border-line align-top">
                    <td className="py-2 pe-3 font-medium">{f.name} <Prov status={f.status as "derived" | "assumption"} source={f.label} /></td>
                    <td className="pe-3 text-[12.5px] text-muted">{f.changed_assumptions.join("; ")}</td>
                    <td className="num pe-3 text-end">{f.stated_intent_pct}% <span className="text-[11px] text-faint">({f.ci[0]}–{f.ci[1]})</span></td>
                    <td className="num pe-3 text-end">{f.future === "baseline" ? "—" : `${(f.stated_intent_pct - r.baseline_stated_intent_pct) >= 0 ? "+" : ""}${(f.stated_intent_pct - r.baseline_stated_intent_pct).toFixed(1)} pts`}</td>
                    <td className="ps-3 text-[12.5px]">{f.top_objection ?? "—"}</td>
                    <td className="ps-3 text-[12px] text-muted">{f.sensitivity ? f.sensitivity.points.map((p) => `${p.magnitude}: ${p.stated_intent_pct}%`).join(" · ") : "—"}</td>
                  </tr>))}
                </tbody>
              </table>
              </div>
              <p className="mt-2 text-[12px] text-muted">{r.disclaimer} Range vs today: {r.range_pts ? `${r.range_pts[0]} to +${r.range_pts[1]} points` : "—"}.</p>
            </>
          )}
        </>
      )}
    </Card>
  );
}
