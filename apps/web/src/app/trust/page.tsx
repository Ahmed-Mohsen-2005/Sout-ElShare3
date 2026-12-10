"use client";
import { Fragment } from "react";
import { Card, Loading, PageHeader, Prov, SimLabel } from "@/components/ui";
import { useRun } from "@/lib/run";

const LIMITATIONS = [
  "Responses come from synthetic agents built from published statistics, not from interviewed Egyptians.",
  "Governorate-level results inherit the precision of national/regional survey tables; small segments are noisy.",
  "Stated intent overstates purchases; modelled conversion uses an assumed rate until pilot or sales data replace it.",
  "No hold-out benchmark has been run yet, so confidence is capped at moderate and no accuracy figure is claimed.",
  "The rules engine ignores ad message text; message tests need the LLM engine.",
  "Social influence follows an explicit anchoring model; it is a hypothesis about word of mouth, not measured network data.",
];

export default function TrustPage() {
  const q = useRun();
  if (!q.data) return <Loading q={q} />;
  const run = q.data;
  const base = run.variants[0].summary;
  return (
    <>
      <PageHeader title="Trust & Validation Center" sub="What this run is built on, how sure we are, and what is not yet validated." right={<SimLabel />} />
      <div className="grid gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-8" title="Dataset registry (inputs used in this run)">
          <table className="w-full text-sm">
            <thead><tr className="text-xs text-muted"><th className="text-start">Fact</th><th className="text-start">Value</th><th className="text-start">Status</th><th className="text-start">Source</th></tr></thead>
            <tbody>{run.run_data.map((r, i) => (
              <tr key={i} className="border-t border-line align-top">
                <td className="py-1.5 pe-2">{r.fact}</td>
                <td className="pe-2 tabular-nums">{String(r.value)}</td>
                <td className="pe-2"><Prov status={r.status} source={r.source} /></td>
                <td className="text-xs text-muted">{r.url ? <a className="text-brand underline" href={r.url} target="_blank" rel="noreferrer">{r.source}</a> : r.source}</td>
              </tr>))}
            </tbody>
          </table>
        </Card>
        <div className="space-y-4 lg:col-span-4">
          <Card title="Confidence explanation">
            <div className="text-2xl font-semibold capitalize">{base.confidence.label}</div>
            <div className="text-xs text-muted">baseline scenario · rubric {base.confidence.rubric} · {base.confidence.points} points</div>
            <ul className="mt-2 space-y-1 text-sm">{base.confidence.reasons.map((r) => (
              <li key={r} className={r.trim().startsWith("-") ? "text-no" : "text-yes"}>{r}</li>))}</ul>
          </Card>
          <Card title="Benchmark suite and calibration">
            <div className="flex items-center gap-2 text-sm"><Prov status="missing" /> No hold-out benchmark run yet</div>
            <div className="mt-1 flex items-center gap-2 text-sm"><Prov status="missing" /> Not calibrated against real purchases</div>
            <p className="mt-2 text-xs text-muted">Performance metrics appear here once validation results exist (M2-13). We do not quote an accuracy figure before it is measured.</p>
          </Card>
        </div>

        <Card className="lg:col-span-6" title="Synthetic population vs published targets">
          <table className="w-full text-sm">
            <thead><tr className="text-xs text-muted"><th className="text-start">Metric</th><th className="text-end">Sample</th><th className="text-end">Target</th><th className="text-end">Gap</th><th className="text-start ps-3">Source</th></tr></thead>
            <tbody>{run.population_check.map((c) => {
              const gap = c.target ? Math.round((100 * (c.sample - c.target)) / c.target) : 0;
              return (
                <tr key={c.metric} className="border-t border-line">
                  <td className="py-1.5">{c.metric}</td>
                  <td className="text-end tabular-nums">{c.sample}</td>
                  <td className="text-end tabular-nums">{c.target}</td>
                  <td className={`text-end tabular-nums ${Math.abs(gap) > 15 ? "text-no" : "text-muted"}`}>{gap > 0 ? "+" : ""}{gap}%</td>
                  <td className="ps-3 text-xs text-muted">{c.source}</td>
                </tr>);
            })}</tbody>
          </table>
        </Card>
        <Card className="lg:col-span-6" title="Subgroup analysis (baseline, sample sizes)">
          <div className="grid grid-cols-2 gap-3 text-sm">
            {Object.entries(base.segments).map(([k, rows]) => (
              <div key={k}>
                <div className="text-xs font-semibold text-muted">{k}</div>
                {rows.map((r) => (
                  <div key={r.segment} className="flex justify-between">
                    <span>{r.segment}</span>
                    <span className={`tabular-nums ${r.n < 10 ? "text-no" : ""}`}>n={r.n} · {r.interested_pct}%</span>
                  </div>))}
              </div>))}
          </div>
          <p className="mt-2 text-[11px] text-muted">Red: fewer than 10 agents, too few to read.</p>
        </Card>

        <Card className="lg:col-span-6" title="Model and prompt versions · reproducibility">
          <dl className="grid grid-cols-2 gap-y-1.5 text-sm">
            {Object.entries(run.versions).map(([k, v]) => (<Fragment key={k}><dt className="text-muted">{k.replace(/_/g, " ")}</dt><dd>{String(v)}</dd></Fragment>))}
            <dt className="text-muted">engine</dt><dd>{run.engine}</dd>
            <dt className="text-muted">consumer model</dt><dd>{run.model ?? "none (rules engine)"}</dd>
            <dt className="text-muted">LLM calls / fallbacks</dt><dd>{run.llm_calls} / {run.llm_fallbacks}</dd>
            <dt className="text-muted">sample size</dt><dd>{run.study.n} agents</dd>
            <dt className="text-muted">runtime</dt><dd>{run.seconds}s</dd>
          </dl>
          <p className="mt-2 text-[11px] text-muted">Same seed and same population across scenarios; rerunning with these settings reproduces the result.</p>
        </Card>
        <Card className="lg:col-span-6" title="Known limitations">
          <ul className="list-disc space-y-1 ps-5 text-sm">{LIMITATIONS.map((l) => <li key={l}>{l}</li>)}</ul>
        </Card>
      </div>
    </>
  );
}
