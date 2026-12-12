"use client";
import { useEffect, useState } from "react";
import { Download, Save } from "lucide-react";
import { exportRunJson, exportScenarioCsv } from "@/lib/export";
import type { Run } from "@ses/api-client";
import { Badge, Btn, Card, DecisionBar, Loading, PageHeader, Prov, SimLabel } from "@/components/ui";
import { PriceResponse, SCEN_COLORS } from "@/components/charts";
import { ParallelEgypt } from "@/components/ParallelEgypt";
import { useMeta, useRun } from "@/lib/run";
import { useLang, useT } from "@/lib/i18n";
import { fmtDate, fmtEGP } from "@/lib/format";
import { confKey } from "@/lib/messages";
import { bestVariant } from "@/lib/derive";

type Saved = { name: string; at: number; scenarios: Run["study"]["scenarios"] };

export default function ScenarioLab() {
  const q = useRun();
  const meta = useMeta();
  const tr = useT();
  const { lang } = useLang();
  const [saved, setSaved] = useState<Saved[]>([]);
  useEffect(() => { setSaved(JSON.parse(localStorage.getItem("ses-scenario-versions") ?? "[]")); }, []); // eslint-disable-line react-hooks/set-state-in-effect -- storage is read after mount on purpose: reading it during render would not match the static HTML (hydration)
  if (!q.data) return <Loading q={q} />;
  const run = q.data;
  const best = bestVariant(run);
  const save = () => {
    const name = prompt(tr("scen.namePrompt"), `v${saved.length + 1}: ${tr("overview.nScenarios", { k: run.variants.length })}`);
    if (!name) return;
    const next = [{ name, at: Date.now(), scenarios: run.study.scenarios }, ...saved];
    setSaved(next);
    localStorage.setItem("ses-scenario-versions", JSON.stringify(next));
  };
  const rows: { label: string; status?: "derived" | "assumption" | "published"; cell: (i: number) => React.ReactNode; tip?: string; source?: string }[] = [
    { label: tr("scen.pricePaid"), cell: (i) => fmtEGP(run.variants[i].brief.price, lang) },
    { label: tr("scen.listDiscount"), cell: (i) => tr("scen.listDiscountVal", { list: fmtEGP(run.variants[i].brief.list_price, lang), pct: run.variants[i].brief.discount_pct }) },
    { label: tr("scen.channel"), cell: (i) => <span dir="auto">{run.variants[i].brief.channel}</span> },
    { label: tr("scen.adMessage"), cell: (i) => run.variants[i].brief.message ? <span dir="auto" className="ar">{run.variants[i].brief.message}</span> : <span className="text-muted">{tr("common.none")}</span> },
    { label: tr("scen.changed"), cell: (i) => i === 0 ? <span className="text-muted">{tr("common.baseline")}</span> :
        Object.keys(run.variants[i].brief.changed_variables).length ? Object.entries(run.variants[i].brief.changed_variables).map(([k, v]) =>
          <span key={k} className="me-1 inline-block rounded-sm border border-line-strong bg-bg px-1.5 text-xs num">{k} = {String(v)}</span>) : tr("common.none") },
    { label: tr("measure.interest"), status: "derived", source: run.variants[0].summary.measures.interest_pct.method, tip: run.variants[0].summary.measures.interest_pct.method,
      cell: (i) => `${run.variants[i].summary.measures.interest_pct.value}%` },
    { label: tr("scen.statedWouldBuy"), status: "derived", cell: (i) => {
        const s = run.variants[i].summary; return <><b>{s.measures.stated_intent_pct.value}%</b> <span className="text-xs text-muted">{tr("common.interval95", { lo: s.interested_ci[0], hi: s.interested_ci[1] })}</span></>; } },
    { label: tr("measure.conversion"), status: "assumption", cell: (i) => `${run.variants[i].summary.measures.modelled_conversion_pct.value}%`, tip: run.variants[0].summary.measures.modelled_conversion_pct.method },
    { label: tr("measure.actual"), cell: () => <Prov status="missing" source={tr("scen.actualSource")} /> },
    { label: tr("scen.medianWtp"), status: "derived", cell: (i) => fmtEGP(run.variants[i].summary.median_wtp, lang) },
    { label: tr("scen.finalMix"), cell: (i) => <DecisionBar counts={run.variants[i].summary.final} /> },
    { label: tr("scen.stability"), status: "derived", cell: (i) => { const s = run.variants[i].summary.stability; return tr("scen.stabilityVal", { runs: s.runs, sd: s.sd, min: s.min, max: s.max }); } },
    { label: tr("scen.topObjection"), status: "derived", cell: (i) => { const o = run.variants[i].summary.objections[0]; return o ? <span className="ar">{o.label} ({o.pct}%)</span> : "—"; } },
    { label: tr("common.confidence"), cell: (i) => <span>{tr(confKey(run.variants[i].summary.confidence.label))}</span> },
  ];
  return (
    <>
      <PageHeader title="Scenario Lab"
        sub={tr("scen.sub", { k: run.variants.length, n: run.study.n, seed: run.study.seed })}
        right={<div className="flex flex-wrap items-center gap-2"><SimLabel /><Btn variant="ghost" onClick={() => exportScenarioCsv(run)}><Download size={14} />CSV</Btn><Btn variant="ghost" onClick={() => exportRunJson(run)}><Download size={14} />JSON</Btn><Btn onClick={save}><Save size={14} />{tr("scen.saveVersion")}</Btn></div>} />
      <Card>
        <div className="overflow-x-auto" tabIndex={0}>
        <table className="w-full min-w-[760px] text-sm">
          <thead>
            <tr>
              <th className="w-56" />
              {run.variants.map((v, i) => (
                <th key={v.brief.scenario_id} className="px-3 pb-2 text-start align-bottom">
                  <span className="me-1 inline-block h-2.5 w-2.5 rounded-full" style={{ background: SCEN_COLORS[i] }} />
                  {v.brief.scenario_name}
                  {i === best && <div className="mt-1"><Badge tone="blue">{tr("scen.highest")}</Badge></div>}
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
        </div>
      </Card>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title={<>{tr("scen.sensitivity")} <Prov status="derived" source={tr("scen.sensitivitySource")} /></>}>
          <PriceResponse run={run} />
          <p className="text-[11px] text-muted">{tr("scen.dashedNote")}</p>
        </Card>
        <Card title={tr("scen.assumptions")}>
          <div className="overflow-x-auto" tabIndex={0}>
          <table className="w-full text-sm">
            <tbody>
              <tr className="border-b border-line"><td className="py-1.5 text-muted">{tr("scen.convRate")} <Prov status="assumption" /></td><td>{tr("scen.allScenarios", { pct: Math.round((run.study.conversion_rate ?? 0.3) * 100) })}</td></tr>
              <tr className="border-b border-line"><td className="py-1.5 text-muted">{tr("scen.refPrice")}</td><td>{run.study.reference_price != null ? fmtEGP(run.study.reference_price, lang) : tr("scen.notStated")}</td></tr>
              <tr className="border-b border-line"><td className="py-1.5 text-muted">{tr("scen.ppm")} <Prov status="assumption" /></td><td>{run.study.purchases_per_month}</td></tr>
              <tr className="border-b border-line"><td className="py-1.5 text-muted">{tr("scen.rounds")}</td><td>{run.study.rounds}</td></tr>
              <tr><td className="py-1.5 text-muted">{tr("scen.model")}</td><td>{String(run.versions.behavioral_model)} · {run.engine} · {meta.data?.message_scoring ? tr("scen.msgScored") : tr("scen.msgIgnored")}</td></tr>
            </tbody>
          </table>
          </div>
          <h3 className="mt-4 mb-1 text-xs font-semibold text-muted">{tr("scen.modelSays")}</h3>
          <ul className="list-disc space-y-1 ps-5 text-sm">{run.recommendations.map((r) => <li key={r} dir="auto">{r}</li>)}</ul>
        </Card>
      </div>
      {saved.length > 0 && (
        <Card className="mt-4" title={tr("scen.savedVersions")}>
          <ul className="text-sm">{saved.map((s) => <li key={s.at} className="border-b border-line py-1.5 last:border-0">{s.name} <span className="text-xs text-muted">· {fmtDate(s.at, lang)} · {s.scenarios.map((x) => x.name).join(" | ")}</span></li>)}</ul>
        </Card>
      )}
      <ParallelEgypt />
    </>
  );
}
