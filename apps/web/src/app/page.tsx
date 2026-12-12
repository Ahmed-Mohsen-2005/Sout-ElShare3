"use client";
import Link from "next/link";
import { ArrowRight, ArrowUpRight, FileText, GitCompare, PenLine, Radio, Zap } from "lucide-react";
import { Badge, Card, DecisionBar, DecisionLegend, Loading, PageHeader, Prov, SimLabel, Stat } from "@/components/ui";
import { useQuery } from "@tanstack/react-query";
import { useRun, useRunId, useRuns } from "@/lib/run";
import { api } from "@/lib/api";
import { bestVariant, interestSeries, statedIntentSeries } from "@/lib/derive";
import { useLang, useT, type MessageKey } from "@/lib/i18n";
import { fmtDate } from "@/lib/format";
import { confKey } from "@/lib/messages";

const CONF_TONE: Record<string, "green" | "amber" | "red" | "gray"> = { high: "green", moderate: "amber", low: "red" };
const statusKey = (s: string): MessageKey => (["completed", "failed", "running", "queued", "paused", "cancelled"].includes(s) ? `status.${s}` : "status.unknown") as MessageKey;

export default function Overview() {
  const q = useRun();
  const runs = useRuns();
  const studies = useQuery({ queryKey: ["studies"], queryFn: () => api.v1.studies(), enabled: !api.isOffline, retry: false });
  const { setRunId } = useRunId();
  const { lang } = useLang();
  const tr = useT();
  const t = (_l: unknown, en: string, ar: string) => (lang === "ar" ? ar : en);  // card titles below already carry both languages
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
              <Badge tone={CONF_TONE[best.summary.confidence.label] ?? "gray"}>{tr("common.confidence")}: {tr(confKey(best.summary.confidence.label))}</Badge>
            </div>
            <h2 className="mt-4 text-[30px] font-semibold leading-[1.15] tracking-[-0.025em]">{best.brief.scenario_name}</h2>
            <p className="mt-3 max-w-xl text-[15px] leading-relaxed text-muted">
              {lift !== 0
                ? tr("overview.heroLift", { k: run.variants.length, n: run.study.n, pts: `${lift > 0 ? "+" : ""}${lift}`, baseline: run.variants[0].brief.scenario_name })
                : tr("overview.hero", { k: run.variants.length, n: run.study.n })}{" "}
              {tr("overview.screeningNotForecast")}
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
              <div className="flex items-center justify-between text-[13px] text-muted"><span>{tr("overview.statedIntentLeading")}</span><Prov status="derived" source={best.summary.measures.stated_intent_pct.method} /></div>
              <div className="num mt-1 text-[48px] font-semibold leading-none tracking-[-0.04em]">{bestIntent}<span className="text-[24px] text-faint">%</span></div>
              {ci && <div className="mt-1.5 text-[12.5px] text-muted">{tr("common.interval95", { lo: ci[0], hi: ci[1] })}</div>}
            </div>
            <div>
              <div className="mb-2 flex items-center justify-between text-[12.5px] text-muted"><span>{tr("overview.finalMix")}</span><DecisionLegend /></div>
              <DecisionBar counts={best.summary.final} />
            </div>
          </div>
        </div>
      </section>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label={tr("overview.baselineIntent")} value={baseIntent} unit="%"
          status={base.measures.stated_intent_pct.status} method={base.measures.stated_intent_pct.method}
          hint={run.variants[0].brief.scenario_name} tint="blue"
          spark={statedIntentSeries(run.variants[0].summary.herding.per_round)} sparkLabel={tr("overview.statedByRound")} />
        <Stat label={tr("measure.interest")} value={best.summary.measures.interest_pct.value} unit="%"
          status="derived" method={best.summary.measures.interest_pct.method} hint={best.brief.scenario_name} tint="violet"
          spark={bestInterest ?? undefined} sparkLabel={bestInterest ? tr("overview.interestByRound") : tr("overview.interestNotRecorded")} />
        <Stat label={tr("measure.conversion")} value={best.summary.measures.modelled_conversion_pct.value} unit="%"
          status={best.summary.measures.modelled_conversion_pct.status} method={best.summary.measures.modelled_conversion_pct.method}
          hint={tr("overview.conversionHint")} tint="green" />
        <Stat label={tr("measure.actual")} value={null} status="missing" method={base.measures.actual_purchases.method}
          hint={tr("overview.actualHint")} tint="gray" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title={t(lang, "Scenarios in this run", "سيناريوهات التشغيل ده")} sub={t(lang, "Same households, same seeds; only the offer changes.", "نفس الأسر ونفس البذور؛ العرض بس هو اللي بيتغير.")} className="lg:col-span-2" flush
          right={<Link href="/scenarios/" className="inline-flex items-center gap-1 text-[13px] font-medium text-brand hover:underline">{tr("nav.scenarios")} <ArrowUpRight size={14} aria-hidden /></Link>}>
          <div className="overflow-x-auto">
          <table className="w-full text-[13.5px]">
            <thead>
              <tr className="border-b border-line text-start text-[12px] text-faint">
                <th className="px-5 py-2.5 text-start font-medium">{tr("common.scenario")}</th>
                <th className="w-[34%] px-3 py-2.5 text-start font-medium">{tr("overview.decisionMix")}</th>
                <th className="px-3 py-2.5 text-end font-medium">{tr("measure.intentShort")}</th>
                <th className="px-5 py-2.5 text-end font-medium">{tr("common.confidence")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {run.variants.map((v, i) => (
                <tr key={v.brief.scenario_id} className="hover:bg-subtle/60">
                  <td className="px-5 py-3.5">
                    <div className="flex items-center gap-2 font-medium">
                      {v.brief.scenario_name}
                      {i === 0 && <Badge>{tr("common.baseline")}</Badge>}
                      {i === b && <Badge tone="blue">{tr("overview.leading")}</Badge>}
                    </div>
                  </td>
                  <td className="px-3 py-3.5"><DecisionBar counts={v.summary.final} thin /></td>
                  <td className="num px-3 py-3.5 text-end font-semibold">{v.summary.measures.stated_intent_pct.value}%</td>
                  <td className="px-5 py-3.5 text-end"><Badge tone={CONF_TONE[v.summary.confidence.label] ?? "gray"}>{tr(confKey(v.summary.confidence.label))}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </Card>

        <Card title={t(lang, "Start here", "ابدأ من هنا")} flush>
          <ul className="divide-y divide-line">
            {[
              { href: "/studio/", icon: PenLine, title: tr("overview.start.studio"), sub: tr("overview.start.studioSub") },
              { href: "/live/", icon: Zap, title: tr("overview.start.live"), sub: tr("overview.start.liveSub") },
              { href: "/simulation/", icon: Radio, title: tr("overview.start.sim"), sub: tr("overview.start.simSub") },
              { href: "/reports/", icon: FileText, title: tr("overview.start.report"), sub: tr("overview.start.reportSub") },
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
          right={<a href="/live/" className="text-[13px] font-medium text-brand hover:underline">{tr("overview.newLiveRun")}</a>}>
          {runs.data?.length ? (
            <ul className="divide-y divide-line text-[13.5px]">
              {runs.data.slice(0, 6).map((r) => (
                <li key={r.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <span className="min-w-0">
                    <span dir="auto" className="block truncate">{r.study_title ?? r.title}</span>
                    <span className="flex flex-wrap items-center gap-x-2 text-[12px] text-faint">
                      <Badge tone={r.status === "completed" ? "green" : r.status === "failed" ? "red" : "blue"}>{tr(statusKey(r.status))}</Badge>
                      {r.engine && <span>{r.engine}</span>}
                      {r.sample_size != null && <span className="num">n={r.sample_size}</span>}
                      {r.scenario_names.length > 0 && <span>{tr("overview.nScenarios", { k: r.scenario_names.length })}</span>}
                      <span className="num">{fmtDate(r.created_at, lang)}</span>
                    </span>
                  </span>
                  <button disabled={r.status !== "completed"} className="shrink-0 rounded-md px-2 py-1 text-[12.5px] font-medium text-brand hover:bg-brand-soft disabled:opacity-40" onClick={() => setRunId(r.id)}>{tr("common.open")}</button>
                </li>
              ))}
            </ul>
          ) : <p className="px-5 py-4 text-[13.5px] text-muted">{tr("overview.noRuns")}</p>}
        </Card>

        <Card title={t(lang, "Drafts awaiting approval", "مسودات في انتظار الموافقة")} sub={tr("overview.draftsSub")} className="lg:col-span-2" flush>
          {drafts.length ? (
            <ul className="divide-y divide-line text-[13.5px]">
              {drafts.slice(0, 5).map((st) => (
                <li key={st.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <span className="min-w-0"><span dir="auto" className="block truncate">{st.title}</span>
                    <span className="num text-[12px] text-faint">{fmtDate(st.updated_at, lang)}</span></span>
                  <Badge tone={st.status === "designed" ? "amber" : "gray"}>{st.status === "designed" ? tr("overview.designed") : tr("overview.draft")}</Badge>
                </li>
              ))}
            </ul>
          ) : <p className="px-5 py-4 text-[13.5px] text-muted">{api.isOffline ? tr("common.needsApi") : tr("overview.noDrafts")}</p>}
        </Card>

        <Card title={t(lang, "Why this confidence", "ليه مستوى الثقة ده")} sub={tr("overview.rubric", { v: base.confidence.rubric })}>
          <ul className="space-y-2 text-[13px]">
            {base.confidence.reasons.map((r) => {
              const plus = r.trim().startsWith("+");
              return (
                <li key={r} className="flex gap-2">
                  <span aria-hidden className={plus ? "text-yes" : "text-accent"}>{plus ? "+" : "−"}</span>
                  <span dir="auto" className="text-muted">{r.replace(/^[+\-]\s*/, "")}</span>
                </li>
              );
            })}
          </ul>
        </Card>
      </div>
    </>
  );
}
