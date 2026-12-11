"use client";
import { Fragment } from "react";
import { useQuery } from "@tanstack/react-query";
import { Badge, Card, Loading, PageHeader, Prov, SimLabel } from "@/components/ui";
import { api } from "@/lib/api";
import { useRun } from "@/lib/run";
import { segStated } from "@/lib/derive";

const LIMITATIONS = [
  "Responses come from synthetic agents built from published statistics, not from interviewed Egyptians.",
  "Governorate-level results inherit the precision of national/regional survey tables; small segments are noisy.",
  "Stated intent overstates purchases; modelled conversion uses an assumed rate until pilot or sales data replace it.",
  "Accuracy against real survey answers is modest (see the hold-out benchmark): confidence is capped at moderate.",
  "The rules engine ignores ad message text; message tests need the LLM engine.",
  "Social influence follows an explicit anchoring model; it is a hypothesis about word of mouth, not measured network data.",
];

export default function TrustPage() {
  const q = useRun();
  // The Trust & Validation Center of the API (M2-13): measured benchmark, ceiling, bias audit, data safety.
  const tc = useQuery({ queryKey: ["trust-center"], queryFn: () => api.v1.trustCenter(), enabled: !api.isOffline });
  if (!q.data) return <Loading q={q} />;
  const run = q.data;
  const base = run.variants[0].summary;
  return (
    <>
      <PageHeader title="Trust & Validation Center" sub="What this run is built on, how sure we are, and what is not yet validated." right={<SimLabel />} />
      <div className="grid gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-8" title="Dataset registry (inputs used in this run)">
          <div className="overflow-x-auto">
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
          </div>
        </Card>
        <div className="space-y-4 lg:col-span-4">
          <Card title="Confidence explanation">
            <div className="text-2xl font-semibold capitalize">{base.confidence.label}</div>
            <div className="text-xs text-muted">baseline scenario · rubric {base.confidence.rubric} · {base.confidence.points} points</div>
            <ul className="mt-2 space-y-1 text-sm">{base.confidence.reasons.map((r) => (
              <li key={r} className={r.trim().startsWith("-") ? "text-no" : "text-yes"}>{r}</li>))}</ul>
          </Card>
          <Card title="Hold-out benchmark">
            {!tc.data ? (
              <p className="text-sm text-muted">{api.isOffline ? "The API is offline; the benchmark result comes from the API." : tc.error ? "The benchmark result could not be loaded." : "Loading…"}</p>
            ) : (
              <>
                <div className="num text-2xl font-semibold">{(100 * tc.data.benchmark_results.headline.mean_absolute_error).toFixed(1)} pts</div>
                <div className="text-xs text-muted">mean absolute error on {tc.data.benchmark.questions_scorable} of {tc.data.benchmark.questions_total} hold-out questions
                  ({tc.data.benchmark_results.headline.within_tolerance} inside the survey&apos;s margin) <Prov status="derived" source={tc.data.benchmark.source} /></div>
                <p className="mt-2 text-[12px] text-muted">{tc.data.benchmark.split_rule}. {tc.data.benchmark.tuning_rule}.</p>
                {tc.data.confidence.ceiling && (
                  <div className="mt-2 text-[12.5px]"><Badge tone="amber">confidence capped at {tc.data.confidence.ceiling.cap}</Badge>
                    <ul className="mt-1 list-disc ps-4 text-muted">{tc.data.confidence.ceiling.reasons.map((r) => <li key={r}>{r}</li>)}</ul></div>)}
                <div className="mt-2 flex items-center gap-2 text-sm"><Prov status="missing" /> Not calibrated against real purchases</div>
              </>
            )}
          </Card>
        </div>

        <Card className="lg:col-span-6" title="Synthetic population vs published targets">
          <div className="overflow-x-auto">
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
          </div>
        </Card>
        <Card className="lg:col-span-6" title="Subgroup analysis (baseline, sample sizes)">
          <div className="grid grid-cols-2 gap-3 text-sm">
            {Object.entries(base.segments).map(([k, rows]) => (
              <div key={k}>
                <div className="text-xs font-semibold text-muted">{k}</div>
                {rows.map((r) => (
                  <div key={r.segment} className="flex justify-between">
                    <span>{r.segment}</span>
                    <span className={`tabular-nums ${r.n < 10 ? "text-no" : ""}`}>n={r.n} · stated intent {segStated(r)}%</span>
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
        {tc.data && (
          <Card className="lg:col-span-12" title="Benchmark questions (observed vs simulated)" sub="Published Arab Barometer IX Egypt percentages; not used to build the personas.">
            <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-xs text-muted"><th className="text-start">Question</th><th className="text-start">Answer</th><th className="text-end">Observed</th><th className="text-end">Simulated</th><th className="text-end">Error</th><th className="text-end">Inside margin</th></tr></thead>
              <tbody>{tc.data.benchmark_results.questions.filter((x) => x.scored).map((x) => (
                <tr key={x.key} className="border-t border-line">
                  <td className="py-1.5 pe-2">{x.question}</td><td className="pe-2 text-muted">{x.response}</td>
                  <td className="num text-end">{Math.round(100 * x.observed)}%</td><td className="num text-end">{Math.round(100 * x.predicted)}%</td>
                  <td className={`num text-end ${x.absolute_error > 0.1 ? "text-no" : ""}`}>{(100 * x.absolute_error).toFixed(1)}</td>
                  <td className="text-end">{x.within_tolerance ? "yes" : "no"}</td>
                </tr>))}
              </tbody>
            </table>
            </div>
          </Card>
        )}
        {tc.data && (
          <Card className="lg:col-span-6" title="Bias audit, data safety and human validation">
            <ul className="space-y-1.5 text-sm">
              {tc.data.bias_audit.findings.map((f) => (
                <li key={f.id}><Badge tone={f.status === "fixed" ? "green" : f.status === "open" ? "red" : "gray"}>{f.id} {f.status}</Badge> <span className="text-muted">{f.area}:</span> {f.finding}</li>))}
            </ul>
            <p className="mt-3 text-sm">Data safety: automated checks {tc.data.data_safety.failed.length > 0
                ? `fail (${tc.data.data_safety.failed.map(String).join(", ")})`
                : (tc.data.data_safety.not_run ?? []).length > 0
                  ? `no failures; ${(tc.data.data_safety.not_run ?? []).map(String).join(", ")} need the repository and run in CI, not here`
                  : "pass"};
              {" "}{tc.data.data_safety.manual_outstanding.length} manual items outstanding.</p>
            <p className="mt-1 text-[11.5px] text-muted">These are repository checks (git history, committed files, documents). A deployed server has no git checkout, so some cannot run here; CI runs all of them on the repository for every pull request.</p>
            <p className="mt-1 text-sm">Human validation: {tc.data.human_validation.state}</p>
          </Card>
        )}
        <Card className="lg:col-span-6" title="Known limitations">
          <ul className="list-disc space-y-1 ps-5 text-sm">{LIMITATIONS.map((l) => <li key={l}>{l}</li>)}</ul>
        </Card>
      </div>
    </>
  );
}
