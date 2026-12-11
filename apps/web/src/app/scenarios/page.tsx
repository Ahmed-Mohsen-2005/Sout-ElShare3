"use client";
import { useEffect, useState } from "react";
import { Download, Save } from "lucide-react";
import { exportRunJson, exportScenarioCsv } from "@/lib/export";
import type { Run } from "@ses/api-client";
import { Badge, Btn, Card, DecisionBar, Loading, PageHeader, Prov, SimLabel } from "@/components/ui";
import { PriceResponse, SCEN_COLORS } from "@/components/charts";
import { ParallelEgypt } from "@/components/ParallelEgypt";
import { useMeta, useRun } from "@/lib/run";
import { bestVariant } from "@/lib/derive";

type Saved = { name: string; at: number; scenarios: Run["study"]["scenarios"] };

export default function ScenarioLab() {
  const q = useRun();
  const meta = useMeta();
  const [saved, setSaved] = useState<Saved[]>([]);
  useEffect(() => { setSaved(JSON.parse(localStorage.getItem("ses-scenario-versions") ?? "[]")); }, []);
  if (!q.data) return <Loading q={q} />;
  const run = q.data;
  const best = bestVariant(run);
  const save = () => {
    const name = prompt("Name this scenario version", `v${saved.length + 1}: ${run.variants.length} scenarios`);
    if (!name) return;
    const next = [{ name, at: Date.now(), scenarios: run.study.scenarios }, ...saved];
    setSaved(next);
    localStorage.setItem("ses-scenario-versions", JSON.stringify(next));
  };
  const rows: { label: string; status?: "derived" | "assumption" | "published"; cell: (i: number) => React.ReactNode; tip?: string; source?: string }[] = [
    { label: "Price paid", cell: (i) => `${run.variants[i].brief.price} EGP` },
    { label: "List price / discount", cell: (i) => `${run.variants[i].brief.list_price} EGP · ${run.variants[i].brief.discount_pct}% off` },
    { label: "Channel", cell: (i) => run.variants[i].brief.channel },
    { label: "Ad message", cell: (i) => run.variants[i].brief.message ? <span dir="rtl" className="ar">{run.variants[i].brief.message}</span> : <span className="text-muted">none</span> },
    { label: "Variables changed vs baseline", cell: (i) => i === 0 ? <span className="text-muted">baseline</span> :
        Object.keys(run.variants[i].brief.changed_variables).length ? Object.entries(run.variants[i].brief.changed_variables).map(([k, v]) =>
          <span key={k} className="me-1 inline-block rounded-sm border border-line-strong bg-bg px-1.5 text-xs num">{k} = {String(v)}</span>) : "none" },
    { label: "Interest", status: "derived", source: run.variants[0].summary.measures.interest_pct.method, tip: run.variants[0].summary.measures.interest_pct.method,
      cell: (i) => `${run.variants[i].summary.measures.interest_pct.value}%` },
    { label: "Stated intent (would buy)", status: "derived", cell: (i) => {
        const s = run.variants[i].summary; return <><b>{s.measures.stated_intent_pct.value}%</b> <span className="text-xs text-muted">95% CI {s.interested_ci[0]}–{s.interested_ci[1]}%</span></>; } },
    { label: "Modelled conversion", status: "assumption", cell: (i) => `${run.variants[i].summary.measures.modelled_conversion_pct.value}%`, tip: run.variants[0].summary.measures.modelled_conversion_pct.method },
    { label: "Actual purchases", cell: () => <Prov status="missing" source="only from real sales or field data" /> },
    { label: "Median WTP", status: "derived", cell: (i) => `${run.variants[i].summary.median_wtp} EGP` },
    { label: "Final decision mix", cell: (i) => <DecisionBar counts={run.variants[i].summary.final} /> },
    { label: "Stability across seeds", status: "derived", cell: (i) => { const s = run.variants[i].summary.stability; return `${s.runs} runs, SD ${s.sd} pts (${s.min}–${s.max}%)`; } },
    { label: "Top objection", status: "derived", cell: (i) => { const o = run.variants[i].summary.objections[0]; return o ? <span className="ar">{o.label} ({o.pct}%)</span> : "—"; } },
    { label: "Confidence", cell: (i) => <span className="capitalize">{run.variants[i].summary.confidence.label}</span> },
  ];
  return (
    <>
      <PageHeader title="Scenario Lab"
        sub={`${run.variants.length} scenarios on the same ${run.study.n} synthetic agents and the same seed (${run.study.seed}); only the variables listed below change.`}
        right={<div className="flex flex-wrap items-center gap-2"><SimLabel /><Btn variant="ghost" onClick={() => exportScenarioCsv(run)}><Download size={14} />CSV</Btn><Btn variant="ghost" onClick={() => exportRunJson(run)}><Download size={14} />JSON</Btn><Btn onClick={save}><Save size={14} />Save scenario version</Btn></div>} />
      <Card className="overflow-x-auto">
        <table className="w-full min-w-[760px] text-sm">
          <thead>
            <tr>
              <th className="w-56" />
              {run.variants.map((v, i) => (
                <th key={v.brief.scenario_id} className="px-3 pb-2 text-start align-bottom">
                  <span className="me-1 inline-block h-2.5 w-2.5 rounded-full" style={{ background: SCEN_COLORS[i] }} />
                  {v.brief.scenario_name}
                  {i === best && <div className="mt-1"><Badge tone="blue">highest stated intent</Badge></div>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.label} className="border-t border-line" title={r.tip}>
                <td className="py-3 pe-3 text-[12.5px] text-muted"><div className="flex flex-col gap-1">{r.label}{r.status && <Prov status={r.status} source={r.source} />}</div></td>
                {run.variants.map((_, i) => <td key={i} className={`num px-3 py-3 ${i === best ? "bg-brand-soft/40" : ""}`}>{r.cell(i)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title={<>Sensitivity: price acceptance by price <Prov status="derived" source="share of agents whose WTP covers each price" /></>}>
          <PriceResponse run={run} />
          <p className="text-[11px] text-muted">Dashed lines mark each scenario&apos;s price. Curves differ only where the scenario changes channel or message.</p>
        </Card>
        <Card title="Assumption comparison">
          <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <tbody>
              <tr className="border-b border-line"><td className="py-1.5 text-muted">Intent → purchase rate <Prov status="assumption" /></td><td>{Math.round((run.study.conversion_rate ?? 0.3) * 100)}% (all scenarios)</td></tr>
              <tr className="border-b border-line"><td className="py-1.5 text-muted">Reference price today</td><td>{run.study.reference_price ?? "not stated"}</td></tr>
              <tr className="border-b border-line"><td className="py-1.5 text-muted">Purchases per month <Prov status="assumption" /></td><td>{run.study.purchases_per_month}</td></tr>
              <tr className="border-b border-line"><td className="py-1.5 text-muted">Word-of-mouth rounds</td><td>{run.study.rounds}</td></tr>
              <tr><td className="py-1.5 text-muted">Behavioural model</td><td>{String(run.versions.behavioral_model)} · {run.engine}{meta.data?.message_scoring ? " · ad messages scored by the creative rubric (assumption)" : " · ad message text does not change the numbers in this run"}</td></tr>
            </tbody>
          </table>
          </div>
          <h3 className="mt-4 mb-1 text-xs font-semibold text-muted">What the model says (computed, not LLM-written)</h3>
          <ul className="list-disc space-y-1 ps-5 text-sm">{run.recommendations.map((r) => <li key={r}>{r}</li>)}</ul>
        </Card>
      </div>
      {saved.length > 0 && (
        <Card className="mt-4" title="Saved scenario versions (this browser)">
          <ul className="text-sm">{saved.map((s) => <li key={s.at} className="border-b border-line py-1.5 last:border-0">{s.name} <span className="text-xs text-muted">· {new Date(s.at).toLocaleString()} · {s.scenarios.map((x) => x.name).join(" | ")}</span></li>)}</ul>
        </Card>
      )}
      <ParallelEgypt />
    </>
  );
}
