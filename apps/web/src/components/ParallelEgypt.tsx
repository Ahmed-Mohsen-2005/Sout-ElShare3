"use client";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Globe2 } from "lucide-react";
import type { Futures } from "@ses/api-client";
import { Badge, Btn, Card, Prov } from "@/components/ui";
import { api } from "@/lib/api";
import { useRunId, useV1Run } from "@/lib/run";
import { useT } from "@/lib/i18n";
import type { MessageKey } from "@/lib/messages";

// Parallel Egypt (M4-14, blueprint 7.9, engine M3-12): the selected run's own population under hypothetical
// market conditions. Every row is "hypothetical, not a forecast"; the observed data behind the population
// does not change.
const OPTIONS = ["higher_price_pressure", "lower_purchasing_power", "competitor_promotion", "better_delivery", "positioning"] as const;

export function ParallelEgypt() {
  const { runId } = useRunId();
  const tr = useT();
  const v1 = useV1Run();
  const [chosen, setChosen] = useState<string[]>([...OPTIONS]);
  const run = useMutation<Futures>({ mutationFn: () => api.v1.futures(v1.data!.id, { futures: chosen, repeats: 2, sensitivity: true }) });
  const unavailable = api.isOffline ? tr("set.apiOffline") : runId === null ? tr("pe.noV1")
    : !v1.isLoading && !v1.data ? tr("pe.legacy") : null;
  const r = run.data;
  return (
    <Card className="mt-4" title={<span className="flex items-center gap-2"><Globe2 size={16} />{tr("pe.title")}</span>}
      sub={tr("pe.sub")}
      right={<Badge tone="amber">{tr("pe.hypothetical")}</Badge>}>
      {unavailable ? <p className="text-sm text-muted">{unavailable}</p> : (
        <>
          <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
            {OPTIONS.map((k) => (
              <label key={k} className="flex items-center gap-1.5">
                <input type="checkbox" checked={chosen.includes(k)}
                  onChange={(e) => setChosen(e.target.checked ? [...chosen, k] : chosen.filter((x) => x !== k))} />{tr(`pe.opt.${k}` as MessageKey)}
              </label>))}
            <Btn disabled={!chosen.length || run.isPending || v1.isLoading} onClick={() => run.mutate()}>{run.isPending ? tr("pe.running") : tr("pe.run")}</Btn>
          </div>
          {run.error && <p className="text-sm text-no">{String((run.error as Error).message)}</p>}
          {r && (
            <>
              <div className="overflow-x-auto" tabIndex={0}>
              <table className="w-full text-sm">
                <thead><tr className="text-xs text-muted"><th className="text-start">{tr("pe.future")}</th><th className="text-start">{tr("pe.changes")}</th>
                  <th className="text-end">{tr("measure.stated")}</th><th className="text-end">{tr("pe.vsToday")}</th><th className="text-start ps-3">{tr("pe.topObjection")}</th><th className="text-start ps-3">{tr("pe.sensitivity")}</th></tr></thead>
                <tbody>{r.futures.map((f) => (
                  <tr key={f.future} className="border-t border-line align-top">
                    <td className="py-2 pe-3 font-medium"><span dir="auto">{f.name}</span> <Prov status={f.status as "derived" | "assumption"} source={f.label} /></td>
                    <td className="pe-3 text-[12.5px] text-muted" dir="auto">{f.changed_assumptions.join("; ")}</td>
                    <td className="num pe-3 text-end">{f.stated_intent_pct}% <span className="text-[11px] text-faint">({f.ci[0]}–{f.ci[1]})</span></td>
                    <td className="num pe-3 text-end">{f.future === "baseline" ? "—" : tr("trust.pts", { v: `${(f.stated_intent_pct - r.baseline_stated_intent_pct) >= 0 ? "+" : ""}${(f.stated_intent_pct - r.baseline_stated_intent_pct).toFixed(1)}` })}</td>
                    <td className="ps-3 text-[12.5px]" dir="auto">{f.top_objection ?? "—"}</td>
                    <td className="ps-3 text-[12px] text-muted">{f.sensitivity ? f.sensitivity.points.map((p) => `${p.magnitude}: ${p.stated_intent_pct}%`).join(" · ") : "—"}</td>
                  </tr>))}
                </tbody>
              </table>
              </div>
              <p className="mt-2 text-[12px] text-muted"><span dir="auto">{r.disclaimer}</span> {tr("pe.range", { r: r.range_pts ? tr("pe.rangeVal", { lo: r.range_pts[0], hi: r.range_pts[1] }) : "—" })}</p>
            </>
          )}
        </>
      )}
    </Card>
  );
}
