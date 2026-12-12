"use client";
import Link from "next/link";
import { ArrowRight, ArrowUpRight, FileText, GitCompare, PenLine, Radio, Zap } from "lucide-react";
import { Badge, Card, DecisionBar, DecisionLegend, Loading, PageHeader, Prov, SimLabel, Stat } from "@/components/ui";
import { useQuery } from "@tanstack/react-query";
import { useRun, useRunId, useRuns } from "@/lib/run";
import { api } from "@/lib/api";
import { bestVariant, interestSeries, statedIntentSeries } from "@/lib/derive";
import { t, useLang } from "@/lib/i18n";

const CONF_TONE: Record<string, "green" | "amber" | "red" | "gray"> = { high: "green", moderate: "amber", low: "red" };

export default function Overview() {
  const q = useRun();
  const runs = useRuns();
  const studies = useQuery({ queryKey: ["studies"], queryFn: () => api.v1.studies(), enabled: !api.isOffline, retry: false });
  const { setRunId } = useRunId();
  const { lang } = useLang();
  const drafts = (studies.data ?? []).filter((st) => st.status === "draft" || st.status === "designed");
  if (!q.data) return <Loading q={q} />;
  const run = q.data;
  const b = bestVariant(run);
  const base = run.variants[0].summary;
  const best = run.variants[b];
  const bestIntent = best.summary.measures.stated_intent_pct.value ?? 0;
  const bestInterest = interestSeries(best.summary.herding.per_round);
  const baseIntent = base.measures.stated_intent_pct.value ?? 0;
  const lift = Math.round((bestIntent - baseIntent) * 10) / 10;
  const ci = best.summary.interested_ci;
  return (
    <>
      <PageHeader title={t(lang, "Overview", "نظرة عامة")}
        sub={run.study.business_question || run.study.product}
        right={<SimLabel />} />

      {/* Answer first: the one question this page exists for. */}
      <section className="relative mb-6 overflow-hidden rounded-xl border border-line bg-panel shadow-card">
        <div aria-hidden className="pointer-events-none absolute inset-y-0 end-0 w-1/2 bg-[radial-gradient(60%_80%_at_100%_0%,#eaf2fd_0%,transparent_70%)]" />
        <div className="relative grid gap-8 p-6 lg:grid-cols-[1.3fr_1fr] lg:p-8">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="blue">{t(lang, "Leading scenario", "السيناريو المتصدر")}</Badge>
              <Badge tone={CONF_TONE[best.summary.confidence.label] ?? "gray"}>{t(lang, "Confidence", "الثقة")}: {best.summary.confidence.label}</Badge>
            </div>
            <h2 className="mt-4 text-[30px] font-semibold leading-[1.15] tracking-[-0.025em]">{best.brief.scenario_name}</h2>
            <p className="mt-3 max-w-xl text-[15px] leading-relaxed text-muted">
              Highest stated intent of the {run.variants.length} scenarios tested on the same {run.study.n} simulated households
              {lift !== 0 && <>, <b className="font-semibold text-ink">{lift > 0 ? "+" : ""}{lift} pts</b> against the baseline ({run.variants[0].brief.scenario_name})</>}.
              This is a screening signal, not a purchase forecast.
            </p>
            <div className="mt-6 flex flex-wrap gap-2">
              <Link href="/reports/" className="inline-flex h-9 items-center gap-1.5 rounded-md bg-ink px-3.5 text-[13.5px] font-medium text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.12)] hover:bg-[#383838]">
                <FileText size={15} aria-hidden /> {t(lang, "Read the decision report", "اقرأ تقرير القرار")}
              </Link>
              <Link href="/scenarios/" className="inline-flex h-9 items-center gap-1.5 rounded-md border border-line bg-panel px-3.5 text-[13.5px] font-medium shadow-card hover:border-line-strong">
                <GitCompare size={15} aria-hidden /> {t(lang, "Compare scenarios", "قارن السيناريوهات")}
              </Link>
            </div>
          </div>
          <div className="grid content-center gap-5 border-line lg:border-s lg:ps-8">
            <div>
              <div className="flex items-center justify-between text-[13px] text-muted"><span>Stated intent, leading scenario</span><Prov status="derived" source={best.summary.measures.stated_intent_pct.method} /></div>
              <div className="num mt-1 text-[48px] font-semibold leading-none tracking-[-0.04em]">{bestIntent}<span className="text-[24px] text-faint">%</span></div>
              {ci && <div className="mt-1.5 text-[12.5px] text-muted">95% interval {ci[0]}–{ci[1]}%</div>}
            </div>
            <div>
              <div className="mb-2 flex items-center justify-between text-[12.5px] text-muted"><span>Final-round mix</span><DecisionLegend /></div>
              <DecisionBar counts={best.summary.final} />
            </div>
          </div>
        </div>
      </section>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Baseline stated intent" value={baseIntent} unit="%"
          status={base.measures.stated_intent_pct.status} method={base.measures.stated_intent_pct.method}
          hint={run.variants[0].brief.scenario_name} tint="blue"
          spark={statedIntentSeries(run.variants[0].summary.herding.per_round)} sparkLabel="stated intent by round" />
        <Stat label="Interest" value={best.summary.measures.interest_pct.value} unit="%"
          status="derived" method={best.summary.measures.interest_pct.method} hint={best.brief.scenario_name} tint="violet"
          spark={bestInterest ?? undefined} sparkLabel={bestInterest ? "interest by round" : "per-round interest not recorded for this run"} />
        <Stat label="Modelled conversion" value={best.summary.measures.modelled_conversion_pct.value} unit="%"
          status={best.summary.measures.modelled_conversion_pct.status} method={best.summary.measures.modelled_conversion_pct.method}
          hint="Uses an assumed intent-to-purchase rate" tint="green" />
        <Stat label="Actual purchases" value={null} status="missing" method={base.measures.actual_purchases.method}
          hint="Needs real sales or field data" tint="gray" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title={t(lang, "Scenarios in this run", "سيناريوهات التشغيل ده")} sub={t(lang, "Same households, same seeds; only the offer changes.", "نفس الأسر ونفس البذور؛ العرض بس هو اللي بيتغير.")} className="lg:col-span-2" flush
          right={<Link href="/scenarios/" className="inline-flex items-center gap-1 text-[13px] font-medium text-brand hover:underline">Scenario Lab <ArrowUpRight size={14} aria-hidden /></Link>}>
          <div className="overflow-x-auto">
          <table className="w-full text-[13.5px]">
            <thead>
              <tr className="border-b border-line text-start text-[12px] text-faint">
                <th className="px-5 py-2.5 text-start font-medium">Scenario</th>
                <th className="w-[34%] px-3 py-2.5 text-start font-medium">Decision mix</th>
                <th className="px-3 py-2.5 text-end font-medium">Intent</th>
                <th className="px-5 py-2.5 text-end font-medium">Confidence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {run.variants.map((v, i) => (
                <tr key={v.brief.scenario_id} className="hover:bg-subtle/60">
                  <td className="px-5 py-3.5">
                    <div className="flex items-center gap-2 font-medium">
                      {v.brief.scenario_name}
                      {i === 0 && <Badge>baseline</Badge>}
                      {i === b && <Badge tone="blue">leading</Badge>}
                    </div>
                  </td>
                  <td className="px-3 py-3.5"><DecisionBar counts={v.summary.final} thin /></td>
                  <td className="num px-3 py-3.5 text-end font-semibold">{v.summary.measures.stated_intent_pct.value}%</td>
                  <td className="px-5 py-3.5 text-end"><Badge tone={CONF_TONE[v.summary.confidence.label] ?? "gray"}>{v.summary.confidence.label}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </Card>

        <Card title={t(lang, "Start here", "ابدأ من هنا")} flush>
          <ul className="divide-y divide-line">
            {[
              { href: "/studio/", icon: PenLine, title: "New study from a brief", sub: "Describe the offer in Arabic or English" },
              { href: "/live/", icon: Zap, title: "Live run from an idea", sub: "Plan, approve, then watch it stream" },
              { href: "/simulation/", icon: Radio, title: "Watch the simulation", sub: "Agents react, then talk to each other" },
              { href: "/reports/", icon: FileText, title: "Decision report", sub: "Evidence, limits and next steps" },
            ].map(({ href, icon: Icon, title, sub }) => (
              <li key={href}>
                <Link href={href} className="group flex items-center gap-3 px-5 py-3.5 hover:bg-subtle/60">
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-md border border-line bg-panel shadow-card"><Icon size={15} aria-hidden /></span>
                  <span className="min-w-0 flex-1"><span className="block text-[13.5px] font-medium">{title}</span><span className="block truncate text-[12.5px] text-muted">{sub}</span></span>
                  <ArrowRight size={15} aria-hidden className="text-faint transition-transform group-hover:translate-x-0.5 rtl:rotate-180" />
                </Link>
              </li>
            ))}
          </ul>
        </Card>

        <Card title={t(lang, "Recent runs", "آخر التشغيلات")} className="lg:col-span-3" flush
          right={<a href="/live/" className="text-[13px] font-medium text-brand hover:underline">New live run</a>}>
          {runs.data?.length ? (
            <ul className="divide-y divide-line text-[13.5px]">
              {runs.data.slice(0, 6).map((r) => (
                <li key={r.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <span className="min-w-0">
                    <span dir="auto" className="block truncate">{r.study_title ?? r.title}</span>
                    <span className="flex flex-wrap items-center gap-x-2 text-[12px] text-faint">
                      <Badge tone={r.status === "completed" ? "green" : r.status === "failed" ? "red" : "blue"}>{r.status}</Badge>
                      {r.engine && <span>{r.engine}</span>}
                      {r.sample_size != null && <span className="num">n={r.sample_size}</span>}
                      {r.scenario_names.length > 0 && <span>{r.scenario_names.length} scenarios</span>}
                      <span className="num">{new Date(r.created_at).toLocaleString(lang === "ar" ? "ar-EG" : "en-GB", { dateStyle: "medium", timeStyle: "short" })}</span>
                    </span>
                  </span>
                  <button disabled={r.status !== "completed"} className="shrink-0 rounded-md px-2 py-1 text-[12.5px] font-medium text-brand hover:bg-brand-soft disabled:opacity-40" onClick={() => setRunId(r.id)}>Open</button>
                </li>
              ))}
            </ul>
          ) : <p className="px-5 py-4 text-[13.5px] text-muted">No saved runs yet. Showing the cached demo run.</p>}
        </Card>

        <Card title={t(lang, "Drafts awaiting approval", "مسودات في انتظار الموافقة")} sub="Studies designed but not run yet" className="lg:col-span-2" flush>
          {drafts.length ? (
            <ul className="divide-y divide-line text-[13.5px]">
              {drafts.slice(0, 5).map((st) => (
                <li key={st.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <span className="min-w-0"><span dir="auto" className="block truncate">{st.title}</span>
                    <span className="num text-[12px] text-faint">{new Date(st.updated_at).toLocaleString(lang === "ar" ? "ar-EG" : "en-GB", { dateStyle: "medium", timeStyle: "short" })}</span></span>
                  <Badge tone={st.status === "designed" ? "amber" : "gray"}>{st.status === "designed" ? "designed" : "draft"}</Badge>
                </li>
              ))}
            </ul>
          ) : <p className="px-5 py-4 text-[13.5px] text-muted">{api.isOffline ? "Needs the API." : "No drafts waiting."}</p>}
        </Card>

        <Card title={t(lang, "Why this confidence", "ليه مستوى الثقة ده")} sub={`Rubric ${base.confidence.rubric}`}>
          <ul className="space-y-2 text-[13px]">
            {base.confidence.reasons.map((r) => {
              const plus = r.trim().startsWith("+");
              return (
                <li key={r} className="flex gap-2">
                  <span aria-hidden className={plus ? "text-yes" : "text-accent"}>{plus ? "+" : "−"}</span>
                  <span className="text-muted">{r.replace(/^[+\-]\s*/, "")}</span>
                </li>
              );
            })}
          </ul>
        </Card>
      </div>
    </>
  );
}
