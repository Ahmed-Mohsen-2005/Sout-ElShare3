"use client";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Card, DecisionBar, Loading, PageHeader, SimLabel, Stat } from "@/components/ui";
import { useRun, useRunId, useRuns } from "@/lib/run";
import { bestVariant } from "@/lib/derive";
import { t, useLang } from "@/lib/i18n";

export default function Overview() {
  const q = useRun();
  const runs = useRuns();
  const { setRunId } = useRunId();
  const { lang } = useLang();
  if (!q.data) return <Loading q={q} />;
  const run = q.data;
  const b = bestVariant(run);
  const base = run.variants[0].summary;
  const best = run.variants[b];
  return (
    <>
      <PageHeader title={t(lang, "Overview", "نظرة عامة")}
        sub={run.study.business_question || run.study.product}
        right={<SimLabel />} />
      <div className="grid gap-4 md:grid-cols-4">
        <Stat label="Baseline stated intent" value={base.measures.stated_intent_pct.value} unit="%"
          status={base.measures.stated_intent_pct.status} method={base.measures.stated_intent_pct.method}
          hint={run.variants[0].brief.scenario_name} />
        <Stat label="Best scenario stated intent" value={best.summary.measures.stated_intent_pct.value} unit="%"
          status="derived" method={best.summary.measures.stated_intent_pct.method} hint={best.brief.scenario_name} />
        <Stat label="Modelled conversion (best)" value={best.summary.measures.modelled_conversion_pct.value} unit="%"
          status={best.summary.measures.modelled_conversion_pct.status} method={best.summary.measures.modelled_conversion_pct.method}
          hint="uses an assumed intent-to-purchase rate" />
        <Stat label="Actual purchases" value={null} status="missing" method={base.measures.actual_purchases.method}
          hint="Only from real sales or field data; none loaded" />
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <Card title="Scenarios in this run" className="lg:col-span-2"
          right={<Link href="/scenarios/" className="text-xs text-brand">Scenario Lab →</Link>}>
          <div className="space-y-3">
            {run.variants.map((v, i) => (
              <div key={v.brief.scenario_id}>
                <div className="mb-1 flex justify-between text-sm">
                  <span>{v.brief.scenario_name}{i === b && <b className="ms-2 text-xs text-yes">highest intent</b>}</span>
                  <span className="tabular-nums text-muted">intent {v.summary.measures.stated_intent_pct.value}% · confidence {v.summary.confidence.label}</span>
                </div>
                <DecisionBar counts={v.summary.final} />
              </div>
            ))}
          </div>
          <p className="mt-3 text-xs text-muted">Bars: final round mix of interested / maybe / no among simulated agents.</p>
        </Card>
        <Card title="Quick start">
          <div className="space-y-2 text-sm">
            <Link href="/studio/" className="flex items-center justify-between rounded-lg border border-line p-3 hover:bg-bg">New study from a brief <ArrowRight size={14} /></Link>
            <Link href="/simulation/" className="flex items-center justify-between rounded-lg border border-line p-3 hover:bg-bg">Open live control room <ArrowRight size={14} /></Link>
            <Link href="/reports/" className="flex items-center justify-between rounded-lg border border-line p-3 hover:bg-bg">Read the decision report <ArrowRight size={14} /></Link>
          </div>
        </Card>
        <Card title="Recent runs" className="lg:col-span-2">
          {runs.data?.length ? (
            <ul className="divide-y divide-line text-sm">
              {runs.data.slice(0, 8).map((r) => (
                <li key={r.id} className="flex items-center justify-between gap-3 py-2">
                  <span className="truncate">#{r.id} {r.title}</span>
                  <button className="text-xs text-brand" onClick={() => setRunId(r.id)}>open</button>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted">No saved runs yet (or the API is offline). Showing the cached demo run.</p>}
        </Card>
        <Card title="Validation notice">
          <p className="text-sm">Confidence: <b>{base.confidence.label}</b> (rubric {base.confidence.rubric}).</p>
          <ul className="mt-2 space-y-1 text-xs text-muted">
            {base.confidence.reasons.map((r) => <li key={r}>{r}</li>)}
          </ul>
        </Card>
      </div>
    </>
  );
}
