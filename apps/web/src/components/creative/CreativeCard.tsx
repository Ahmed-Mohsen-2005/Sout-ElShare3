"use client";
import type { CreativeInput, CreativeRow } from "@ses/api-client";
import { Badge, Prov } from "@/components/ui";
import { DimensionBars, rubricSource } from "./DimensionBars";
import { useT } from "@/lib/i18n";
import { confKey } from "@/lib/messages";

// One ranked creative: simulated stated intent and interest (separate, derived), the difference against the baseline,
// rubric scores (assumption) and the rubric's notes.
export function CreativeCard({ row, input, best, rubric, showFatigue }: {
  row: CreativeRow; input?: CreativeInput; best: boolean; rubric?: string; showFatigue: boolean;
}) {
  const tr = useT();
  const vs = row.vs_baseline;
  const conf = row.confidence?.label ?? "—";
  const interp = row.interpretations ?? { positive: [], negative: [] };
  return (
    <li className="grid gap-5 px-5 py-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,340px)]">
      <div className="min-w-0 space-y-3">
        <div className="flex flex-wrap items-center gap-2 text-[13px]">
          <span className="num grid h-6 w-6 place-items-center rounded-full bg-subtle text-[12px] font-semibold text-muted ring-1 ring-line">{row.rank}</span>
          <span className="font-semibold" dir="auto">{row.name}</span>
          {best && <Badge tone="blue">{tr("bi.whyIntent")}</Badge>}
          <Badge tone={conf === "low" ? "amber" : "gray"}>{tr("ccard.confidence", { c: conf === "—" ? conf : tr(confKey(conf)) })}</Badge>
        </div>
        {input?.message && <p dir="auto" className="ar break-words text-[14px] leading-relaxed">{input.message}</p>}
        {input?.slogan && <p dir="auto" className="ar break-words text-[12.5px] text-muted">{tr("ccard.slogan", { s: input.slogan })}</p>}

        <div className="grid gap-3 sm:grid-cols-3">
          <div className="rounded-md border border-line p-3">
            <div className="flex items-center justify-between text-[11.5px] text-muted"><span>{tr("measure.stated")}</span>
              <Prov compact status="derived" source={tr("ccard.statedSource")} /></div>
            <div className="num mt-1 text-[22px] font-semibold">{row.stated_intent_pct}%</div>
            <div className="num text-[11px] text-faint">{tr("common.interval95", { lo: row.ci[0], hi: row.ci[1] })}</div>
          </div>
          <div className="rounded-md border border-line p-3">
            <div className="flex items-center justify-between text-[11.5px] text-muted"><span>{tr("measure.interest")}</span>
              <Prov compact status="derived" source={tr("ccard.interestSource")} /></div>
            <div className="num mt-1 text-[22px] font-semibold">{row.interest_pct}%</div>
          </div>
          <div className="rounded-md border border-line p-3">
            <div className="flex items-center justify-between text-[11.5px] text-muted"><span>{tr("ccard.vsBaseline")}</span>
              {vs && <Prov compact status="derived" source={vs.method} />}</div>
            {vs ? (
              <>
                <div className="num mt-1 text-[22px] font-semibold">{tr("trust.pts", { v: `${vs.diff_pts > 0 ? "+" : ""}${vs.diff_pts}` })}</div>
                <div className="num text-[11px] text-faint">[{vs.lower_pts}, {vs.upper_pts}] · {vs.clear ? tr("cre.clear") : tr("ccard.notClear")}</div>
              </>
            ) : <div className="mt-1 text-[13px] text-muted">{tr("common.baseline")}</div>}
          </div>
        </div>

        {row.top_objection && <p className="text-[12.5px] text-muted">{tr("ccard.topObjection")} <span dir="auto" className="ar text-ink">{row.top_objection}</span></p>}

        {row.confusing_phrases.length > 0 && (
          <div>
            <div className="mb-1 flex items-center gap-2 text-[12px] font-medium text-muted">{tr("ccard.confusing")} <Prov compact status="assumption" source={rubricSource(row, rubric)} /></div>
            <ul className="space-y-1 text-[12.5px]">{row.confusing_phrases.map((c) => <li key={c.phrase}><span dir="auto" className="ar">«{c.phrase}»</span> <span className="text-faint" dir="auto">· {c.why}</span></li>)}</ul>
          </div>
        )}

        <div>
          <div className="mb-1 text-[12px] font-medium text-muted">{tr("ccard.interpretations")}</div>
          {interp.positive.length || interp.negative.length ? (
            <div className="grid gap-2 text-[12.5px] sm:grid-cols-2">
              <ul className="space-y-1">{interp.positive.map((x) => <li key={x} dir="auto" className="ar">+ {x}</li>)}</ul>
              <ul className="space-y-1">{interp.negative.map((x) => <li key={x} dir="auto" className="ar">− {x}</li>)}</ul>
            </div>
          ) : <p className="text-[12.5px] text-faint">{tr("ccard.notOnRules")}</p>}
        </div>

        {row.suggestions.length > 0 && (
          <div>
            <div className="mb-1 flex items-center gap-2 text-[12px] font-medium text-muted">{tr("ccard.suggested")} <Prov compact status="assumption" source={rubricSource(row, rubric)} /></div>
            <ul className="space-y-1 text-[12.5px]">
              {row.suggestions.map((s, k) => (
                <li key={k} className="break-words"><span dir="auto" className="ar">{s.original ?? tr("ccard.add")}</span> → <span dir="auto" className="ar">{s.suggested ?? "—"}</span>
                  {s.reason && <span className="text-faint" dir="auto"> ({s.reason})</span>}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <div className="space-y-4">
        <DimensionBars row={row} rubric={rubric} />
        {showFatigue && row.fatigue_curve.length > 0 && (
          <div>
            <div className="mb-1.5 flex items-center justify-between text-[12px] text-muted"><span>{tr("ccard.retained")}</span>
              <Prov status="assumption" source={tr("ccard.wearSource")} /></div>
            <div className="flex h-16 items-end gap-1">
              {row.fatigue_curve.map((f) => (
                <div key={f.exposures} className="flex flex-1 flex-col items-center gap-1" title={tr("ccard.retainedTip", { x: f.exposures, pct: Math.round(f.retained * 100) })}>
                  <div className="w-full rounded-t bg-[#c9d7f2]" style={{ height: `${Math.max(3, f.retained * 52)}px` }} />
                  <span className="num text-[10px] text-faint">{f.exposures}</span>
                </div>
              ))}
            </div>
          </div>
        )}
        {row.limitations.length > 0 && (
          <ul className="list-disc space-y-0.5 ps-4 text-[11px] text-faint">{row.limitations.map((l) => <li key={l} dir="auto">{l}</li>)}</ul>
        )}
      </div>
    </li>
  );
}
