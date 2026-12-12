"use client";
import { Fragment } from "react";
import { useQuery } from "@tanstack/react-query";
import { Badge, Card, Loading, PageHeader, Prov, SimLabel } from "@/components/ui";
import { api } from "@/lib/api";
import { useRun } from "@/lib/run";
import { segStated } from "@/lib/derive";
import { useLang, useT } from "@/lib/i18n";
import { fmtNum } from "@/lib/format";
import { confKey, type MessageKey } from "@/lib/messages";

const LIMITATIONS = [1, 2, 3, 4, 5, 6].map((i) => `trust.lim${i}` as MessageKey);

export default function TrustPage() {
  const q = useRun();
  const tr = useT();
  const { lang } = useLang();
  // The Trust & Validation Center of the API (M2-13): measured benchmark, ceiling, bias audit, data safety.
  const tc = useQuery({ queryKey: ["trust-center"], queryFn: () => api.v1.trustCenter(), enabled: !api.isOffline });
  if (!q.data) return <Loading q={q} />;
  const run = q.data;
  const base = run.variants[0].summary;
  return (
    <>
      <PageHeader title="Trust & Validation Center" sub={tr("trust.sub")} right={<SimLabel />} />
      <div className="grid gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-8" title={tr("trust.registry")}>
          <div className="overflow-x-auto" tabIndex={0}>
          <table className="w-full text-sm">
            <thead><tr className="text-xs text-muted"><th className="text-start">{tr("trust.fact")}</th><th className="text-start">{tr("trust.value")}</th><th className="text-start">{tr("trust.status")}</th><th className="text-start">{tr("trust.source")}</th></tr></thead>
            <tbody>{run.run_data.map((r, i) => (
              <tr key={i} className="border-t border-line align-top">
                <td className="py-1.5 pe-2" dir="auto">{r.fact}</td>
                <td className="pe-2 tabular-nums">{String(r.value)}</td>
                <td className="pe-2"><Prov status={r.status} source={r.source} /></td>
                <td className="text-xs text-muted">{r.url ? <a className="text-brand underline" href={r.url} target="_blank" rel="noreferrer">{r.source}</a> : r.source}</td>
              </tr>))}
            </tbody>
          </table>
          </div>
        </Card>
        <div className="space-y-4 lg:col-span-4">
          <Card title={tr("trust.confExplain")}>
            <div className="text-2xl font-semibold">{tr(confKey(base.confidence.label))}</div>
            <div className="text-xs text-muted">{tr("trust.confMeta", { r: base.confidence.rubric, p: base.confidence.points })}</div>
            <ul className="mt-2 space-y-1 text-sm">{base.confidence.reasons.map((r) => (
              <li key={r} dir="auto" className={r.trim().startsWith("-") ? "text-no" : "text-yes"}>{r}</li>))}</ul>
          </Card>
          <Card title={tr("trust.benchmark")}>
            {!tc.data ? (
              <p className="text-sm text-muted">{api.isOffline ? tr("trust.benchOffline") : tc.error ? tr("trust.benchError") : tr("trust.loading")}</p>
            ) : (
              <>
                <div className="num text-2xl font-semibold">{tr("trust.pts", { v: fmtNum(Number((100 * tc.data.benchmark_results.headline.mean_absolute_error).toFixed(1)), lang) })}</div>
                <div className="text-xs text-muted">{tr("trust.maeLine", { k: tc.data.benchmark.questions_scorable, n: tc.data.benchmark.questions_total, w: tc.data.benchmark_results.headline.within_tolerance })} <Prov status="derived" source={tc.data.benchmark.source} /></div>
                <p className="mt-2 text-[12px] text-muted" dir="auto">{tc.data.benchmark.split_rule}. {tc.data.benchmark.tuning_rule}.</p>
                {tc.data.confidence.ceiling && (
                  <div className="mt-2 text-[12.5px]"><Badge tone="amber">{tr("trust.capped", { c: tr(confKey(tc.data.confidence.ceiling.cap)) })}</Badge>
                    <ul className="mt-1 list-disc ps-4 text-muted">{tc.data.confidence.ceiling.reasons.map((r) => <li key={r} dir="auto">{r}</li>)}</ul></div>)}
                <div className="mt-2 flex items-center gap-2 text-sm"><Prov status="missing" /> {tr("trust.notCalibrated")}</div>
              </>
            )}
          </Card>
        </div>

        <Card className="lg:col-span-6" title={tr("trust.popVsTargets")}>
          <div className="overflow-x-auto" tabIndex={0}>
          <table className="w-full text-sm">
            <thead><tr className="text-xs text-muted"><th className="text-start">{tr("trust.metric")}</th><th className="text-end">{tr("trust.sample")}</th><th className="text-end">{tr("trust.target")}</th><th className="text-end">{tr("trust.gap")}</th><th className="text-start ps-3">{tr("trust.source")}</th></tr></thead>
            <tbody>{run.population_check.map((c) => {
              const gap = c.target ? Math.round((100 * (c.sample - c.target)) / c.target) : 0;
              return (
                <tr key={c.metric} className="border-t border-line">
                  <td className="py-1.5" dir="auto">{c.metric}</td>
                  <td className="text-end tabular-nums">{c.sample}</td>
                  <td className="text-end tabular-nums">{c.target}</td>
                  <td className={`text-end tabular-nums ${Math.abs(gap) > 15 ? "text-no" : "text-muted"}`}>{gap > 0 ? "+" : ""}{gap}%</td>
                  <td className="ps-3 text-xs text-muted">{c.source}</td>
                </tr>);
            })}</tbody>
          </table>
          </div>
        </Card>
        <Card className="lg:col-span-6" title={tr("trust.subgroups")}>
          <div className="grid grid-cols-2 gap-3 text-sm">
            {Object.entries(base.segments).map(([k, rows]) => (
              <div key={k}>
                <div className="text-xs font-semibold text-muted">{k}</div>
                {rows.map((r) => (
                  <div key={r.segment} className="flex justify-between">
                    <span>{r.segment}</span>
                    <span className={`tabular-nums ${r.n < 10 ? "text-no" : ""}`}>{tr("trust.segLine", { n: r.n, pct: segStated(r) ?? "—" })}</span>
                  </div>))}
              </div>))}
          </div>
          <p className="mt-2 text-[11px] text-muted">{tr("trust.redNote")}</p>
        </Card>

        <Card className="lg:col-span-6" title={tr("trust.versions")}>
          <dl className="grid grid-cols-2 gap-y-1.5 text-sm">
            {Object.entries(run.versions).map(([k, v]) => (<Fragment key={k}><dt className="text-muted">{k.replace(/_/g, " ")}</dt><dd>{String(v)}</dd></Fragment>))}
            <dt className="text-muted">{tr("trust.v.engine")}</dt><dd>{run.engine}</dd>
            <dt className="text-muted">{tr("trust.v.model")}</dt><dd>{run.model ?? tr("trust.v.noModel")}</dd>
            <dt className="text-muted">{tr("trust.v.calls")}</dt><dd>{run.llm_calls} / {run.llm_fallbacks}</dd>
            <dt className="text-muted">{tr("trust.v.n")}</dt><dd>{tr("trust.v.nVal", { n: run.study.n })}</dd>
            <dt className="text-muted">{tr("trust.v.runtime")}</dt><dd>{tr("trust.v.seconds", { s: run.seconds })}</dd>
          </dl>
          <p className="mt-2 text-[11px] text-muted">{tr("trust.reproNote")}</p>
        </Card>
        {tc.data && (
          <Card className="lg:col-span-12" title={tr("trust.benchQs")} sub={tr("trust.benchQsSub")}>
            <div className="overflow-x-auto" tabIndex={0}>
            <table className="w-full text-sm">
              <thead><tr className="text-xs text-muted"><th className="text-start">{tr("trust.q")}</th><th className="text-start">{tr("trust.answer")}</th><th className="text-end">{tr("trust.observed")}</th><th className="text-end">{tr("trust.simulated")}</th><th className="text-end">{tr("trust.error")}</th><th className="text-end">{tr("trust.inside")}</th></tr></thead>
              <tbody>{tc.data.benchmark_results.questions.filter((x) => x.scored).map((x) => (
                <tr key={x.key} className="border-t border-line">
                  <td className="py-1.5 pe-2" dir="auto">{x.question}</td><td className="pe-2 text-muted" dir="auto">{x.response}</td>
                  <td className="num text-end">{Math.round(100 * x.observed)}%</td><td className="num text-end">{Math.round(100 * x.predicted)}%</td>
                  <td className={`num text-end ${x.absolute_error > 0.1 ? "text-no" : ""}`}>{(100 * x.absolute_error).toFixed(1)}</td>
                  <td className="text-end">{x.within_tolerance ? tr("trust.yes") : tr("trust.no")}</td>
                </tr>))}
              </tbody>
            </table>
            </div>
          </Card>
        )}
        {tc.data && (
          <Card className="lg:col-span-6" title={tr("trust.bias")}>
            <ul className="space-y-1.5 text-sm">
              {tc.data.bias_audit.findings.map((f) => (
                <li key={f.id}><Badge tone={f.status === "fixed" ? "green" : f.status === "open" ? "red" : "gray"}>{f.id} {f.status}</Badge> <span className="text-muted" dir="auto">{f.area}:</span> <span dir="auto">{f.finding}</span></li>))}
            </ul>
            <p className="mt-3 text-sm">{tr("trust.safety", { result: tc.data.data_safety.failed.length > 0
                ? tr("trust.safetyFail", { list: tc.data.data_safety.failed.map(String).join(", ") })
                : (tc.data.data_safety.not_run ?? []).length > 0
                  ? tr("trust.safetyNotRun", { list: (tc.data.data_safety.not_run ?? []).map(String).join(", ") })
                  : tr("trust.safetyPass"), k: tc.data.data_safety.manual_outstanding.length })}</p>
            <p className="mt-1 text-[11.5px] text-muted">{tr("trust.safetyNote")}</p>
            <p className="mt-1 text-sm">{tr("trust.humanValidation")} <span dir="auto">{tc.data.human_validation.state}</span></p>
          </Card>
        )}
        <Card className="lg:col-span-6" title={tr("trust.limitations")}>
          <ul className="list-disc space-y-1 ps-5 text-sm">{LIMITATIONS.map((l) => <li key={l}>{tr(l)}</li>)}</ul>
        </Card>
      </div>
    </>
  );
}
