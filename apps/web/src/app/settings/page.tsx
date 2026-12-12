"use client";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, RotateCcw } from "lucide-react";
import { Badge, Btn, Card, Loading, PageHeader, Prov } from "@/components/ui";
import { useMeta } from "@/lib/run";
import { api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useLang, useT } from "@/lib/i18n";
import { fmtNum } from "@/lib/format";

const ctl = "h-9 w-full rounded-md border border-line bg-panel px-3 text-[13.5px] shadow-card outline-none hover:border-line-strong focus:border-brand focus:ring-3 focus:ring-brand/15";

function Row({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-2 border-b border-line py-4 last:border-0 md:grid-cols-[1fr_280px] md:items-center md:gap-8">
      <div><div className="text-[13.5px] font-medium">{label}</div>{hint && <div className="mt-0.5 text-[12.5px] text-muted">{hint}</div>}</div>
      <div>{children}</div>
    </div>
  );
}

export default function Settings() {
  const q = useMeta();
  const { lang, setLang } = useLang();
  const tr = useT();
  const { prefs, update, reset } = usePrefs();
  const cov = useQuery({ queryKey: ["coverage"], queryFn: () => api.v1.coverage(), enabled: !api.isOffline, retry: false });
  const usage = useQuery({ queryKey: ["usage"], queryFn: () => api.v1.usage(), enabled: !api.isOffline, retry: false });
  if (!q.data) return <Loading q={q} />;
  const m = q.data;
  return (
    <>
      <PageHeader title={tr("set.title")}
        sub={tr("set.sub")} />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title={tr("set.prefs")} sub={tr("set.prefsSub")} className="lg:col-span-2">
          <Row label={tr("set.lang")} hint={tr("set.langHint")}>
            <div role="group" className="flex rounded-md bg-subtle p-0.5 text-[13px]">
              {(["en", "ar"] as const).map((l) => (
                <button key={l} onClick={() => setLang(l)} aria-pressed={lang === l}
                  className={`h-8 flex-1 rounded-[5px] font-medium ${lang === l ? "bg-panel shadow-card ring-1 ring-line" : "text-muted"}`}>{l === "en" ? "English" : "العربية"}</button>
              ))}
            </div>
          </Row>
          <Row label={tr("set.engine")} hint={tr("set.engineHint")}>
            <select aria-label={tr("set.engine")} className={ctl} value={prefs.engine} onChange={(e) => update({ engine: e.target.value as "rules" | "auto" })}>
              <option value="rules">{tr("live.engineRules")}</option>
              <option value="auto" disabled={!m.llm_available}>{m.llm_available ? tr("set.auto") : tr("set.autoNoKey")}</option>
            </select>
          </Row>
          <Row label={tr("set.seed")} hint={tr("set.seedHint")}>
            <input type="number" aria-label={tr("set.seed")} className={ctl} value={prefs.seed} onChange={(e) => update({ seed: Number(e.target.value) || 0 })} />
          </Row>
          <Row label={tr("set.speed")} hint={tr("set.speedHint")}>
            <div className="flex items-center gap-3"><input type="range" aria-label={tr("set.speed")} min={5} max={200} className="flex-1" value={prefs.replaySpeed} onChange={(e) => update({ replaySpeed: Number(e.target.value) })} /><span className="num w-10 text-end text-[13px]">{prefs.replaySpeed}</span></div>
          </Row>
          <div className="pt-4"><Btn variant="ghost" onClick={reset}><RotateCcw size={13} /> {tr("set.reset")}</Btn></div>
        </Card>

        <Card title={tr("set.models")}>
          <dl className="space-y-3 text-[13.5px]">
            <div className="flex items-center justify-between gap-3"><dt className="text-muted">{tr("set.key")}</dt><dd>{m.llm_available ? <Badge tone="green">{tr("set.configured")}</Badge> : <Badge tone="amber">{tr("set.notSet")}</Badge>}</dd></div>
            <div className="flex items-center justify-between gap-3"><dt className="text-muted">{tr("set.consumer")}</dt><dd className="mono text-[12.5px]">{m.model}</dd></div>
            <div className="flex items-center justify-between gap-3"><dt className="text-muted">{tr("set.maxAgents")}</dt><dd className="num">{fmtNum(m.max_agents, lang)}</dd></div>
            <div className="flex items-center justify-between gap-3"><dt className="text-muted">{tr("set.herding")}</dt><dd className="num" dir="ltr">λ={m.herding.lambda} · step ≤ {m.herding.max_step}</dd></div>
            <div className="flex items-center justify-between gap-3"><dt className="text-muted">API</dt><dd>{api.isOffline ? <Badge tone="amber">{tr("set.offline")}</Badge> : <Badge tone="green">{tr("set.connected")}</Badge>}</dd></div>
          </dl>
          <p className="mt-4 border-t border-line pt-3 text-[12px] text-faint">{tr("set.keysNote")}</p>
        </Card>

        <Card title={tr("set.sources")} flush className="lg:col-span-2"
          sub={cov.data ? tr("set.datasetVersion", { v: cov.data.dataset_version }) : tr("set.engineInputs")}>
          {cov.data ? (
            <div className="overflow-x-auto" tabIndex={0}>
            <table className="w-full text-[13px]">
              <thead><tr className="border-b border-line text-[12px] text-faint"><th className="px-5 py-2.5 text-start font-medium">{tr("trust.source")}</th><th className="px-3 py-2.5 text-start font-medium">{tr("set.usedFor")}</th><th className="px-5 py-2.5 text-end font-medium">{tr("trust.status")}</th></tr></thead>
              <tbody className="divide-y divide-line">
                {cov.data.datasets.map((d) => (
                  <tr key={d.file}>
                    <td className="px-5 py-3"><div className="font-medium">{d.url ? <a href={d.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:underline">{d.name}<ExternalLink size={11} aria-hidden /></a> : d.name}</div><div className="mono text-[11.5px] text-faint">{d.file}</div></td>
                    <td className="px-3 py-3 text-muted" dir="auto">{d.used_for}</td>
                    <td className="px-5 py-3 text-end">{d.status ? <Prov status={d.status as "published"} /> : <span className="text-[12px] text-faint">{tr("set.na")}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          ) : <p className="px-5 py-4 text-[13.5px] text-muted">{cov.isLoading ? tr("trust.loading") : tr("common.needsApi")}</p>}
        </Card>

        <Card title={tr("set.inflators")} sub={tr("set.inflatorsSub")}>
          <ul className="space-y-2 text-[13.5px]">
            {Object.entries(m.inflators).map(([k, v]) => <li key={k} className="flex justify-between"><span className="text-muted">{k}</span><span className="num">×{v}</span></li>)}
          </ul>
        </Card>
        <Card title={tr("set.usage")} sub={tr("set.usageSub")}>
          {!usage.data ? <p className="text-sm text-muted">{api.isOffline ? tr("set.apiOffline") : usage.error ? tr("set.usageError") : tr("trust.loading")}</p> : (
            <dl className="grid grid-cols-2 gap-y-1.5 text-sm">
              <dt className="text-muted">{tr("set.plan")}</dt><dd dir="auto">{usage.data.plan}</dd>
              <dt className="text-muted">{tr("set.period")}</dt><dd>{usage.data.period}</dd>
              <dt className="text-muted">{tr("set.runs")}</dt><dd className="num">{usage.data.limits.runs_per_month != null ? tr("set.runsOf", { k: usage.data.runs, n: usage.data.limits.runs_per_month }) : usage.data.runs}</dd>
              <dt className="text-muted">{tr("set.agentsSim")}</dt><dd className="num">{fmtNum(usage.data.agents_simulated, lang)}</dd>
              <dt className="text-muted">{tr("studio.llmCalls")}</dt><dd className="num">{fmtNum(usage.data.llm_calls, lang)}</dd>
              <dt className="text-muted">{tr("set.llmCost")}</dt><dd>{usage.data.llm_cost_usd == null ? (usage.data.llm_calls ? tr("set.unknown") : tr("common.none")) : `$${usage.data.llm_cost_usd}`}</dd>
              <dt className="text-muted">{tr("set.reports")}</dt><dd className="num">{usage.data.reports}</dd>
              <dt className="text-muted">{tr("set.agentLimit")}</dt><dd>{usage.data.limits.max_agents ?? tr("set.noLimit")}</dd>
            </dl>)}
        </Card>
      </div>
    </>
  );
}
