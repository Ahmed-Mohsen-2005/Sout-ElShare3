"use client";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, RotateCcw } from "lucide-react";
import { Badge, Btn, Card, Loading, PageHeader, Prov } from "@/components/ui";
import { useMeta } from "@/lib/run";
import { api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { t, useLang } from "@/lib/i18n";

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
  const { prefs, update, reset } = usePrefs();
  const cov = useQuery({ queryKey: ["coverage"], queryFn: () => api.v1.coverage(), enabled: !api.isOffline, retry: false });
  const usage = useQuery({ queryKey: ["usage"], queryFn: () => api.v1.usage(), enabled: !api.isOffline, retry: false });
  if (!q.data) return <Loading q={q} />;
  const m = q.data;
  return (
    <>
      <PageHeader title={t(lang, "Workspace Settings", "إعدادات مساحة العمل")}
        sub="Preferences are saved in this browser. Models, keys and data come from the API and are shown read-only." />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Preferences" sub="Used as defaults by Live Run and the control room" className="lg:col-span-2">
          <Row label="Language" hint="Interface language; Arabic switches the layout to right-to-left">
            <div role="group" className="flex rounded-md bg-subtle p-0.5 text-[13px]">
              {(["en", "ar"] as const).map((l) => (
                <button key={l} onClick={() => setLang(l)} aria-pressed={lang === l}
                  className={`h-8 flex-1 rounded-[5px] font-medium ${lang === l ? "bg-panel shadow-card ring-1 ring-line" : "text-muted"}`}>{l === "en" ? "English" : "العربية"}</button>
              ))}
            </div>
          </Row>
          <Row label="Default engine" hint="rules is free and instant; auto uses LLM consumer agents when an API key is set">
            <select className={ctl} value={prefs.engine} onChange={(e) => update({ engine: e.target.value as "rules" | "auto" })}>
              <option value="rules">rules (free, instant)</option>
              <option value="auto" disabled={!m.llm_available}>auto (LLM agents){m.llm_available ? "" : " · no key on the server"}</option>
            </select>
          </Row>
          <Row label="Default seed" hint="Same seed and population across scenarios keeps comparisons fair and runs reproducible">
            <input type="number" className={ctl} value={prefs.seed} onChange={(e) => update({ seed: Number(e.target.value) || 0 })} />
          </Row>
          <Row label="Live replay speed" hint="Events per second shown in Live Run (the run itself is not slowed down)">
            <div className="flex items-center gap-3"><input type="range" min={5} max={200} className="flex-1" value={prefs.replaySpeed} onChange={(e) => update({ replaySpeed: Number(e.target.value) })} /><span className="num w-10 text-end text-[13px]">{prefs.replaySpeed}</span></div>
          </Row>
          <div className="pt-4"><Btn variant="ghost" onClick={reset}><RotateCcw size={13} /> Reset to defaults</Btn></div>
        </Card>

        <Card title="Models and keys">
          <dl className="space-y-3 text-[13.5px]">
            <div className="flex items-center justify-between gap-3"><dt className="text-muted">LLM key on server</dt><dd>{m.llm_available ? <Badge tone="green">configured</Badge> : <Badge tone="amber">not set · rules only</Badge>}</dd></div>
            <div className="flex items-center justify-between gap-3"><dt className="text-muted">Consumer agents</dt><dd className="mono text-[12.5px]">{m.model}</dd></div>
            <div className="flex items-center justify-between gap-3"><dt className="text-muted">Max agents per run</dt><dd className="num">{m.max_agents}</dd></div>
            <div className="flex items-center justify-between gap-3"><dt className="text-muted">Herding model</dt><dd className="num">λ={m.herding.lambda} · step ≤ {m.herding.max_step}</dd></div>
            <div className="flex items-center justify-between gap-3"><dt className="text-muted">API</dt><dd>{api.isOffline ? <Badge tone="amber">offline · cached data</Badge> : <Badge tone="green">connected</Badge>}</dd></div>
          </dl>
          <p className="mt-4 border-t border-line pt-3 text-[12px] text-faint">Keys live in the server&apos;s .env and are never sent to the browser.</p>
        </Card>

        <Card title="Data sources" flush className="lg:col-span-2"
          sub={cov.data ? `Dataset version ${cov.data.dataset_version}` : "Engine inputs in data/processed"}>
          {cov.data ? (
            <div className="overflow-x-auto">
            <table className="w-full text-[13px]">
              <thead><tr className="border-b border-line text-[12px] text-faint"><th className="px-5 py-2.5 text-start font-medium">Source</th><th className="px-3 py-2.5 text-start font-medium">Used for</th><th className="px-5 py-2.5 text-end font-medium">Status</th></tr></thead>
              <tbody className="divide-y divide-line">
                {cov.data.datasets.map((d) => (
                  <tr key={d.file}>
                    <td className="px-5 py-3"><div className="font-medium">{d.url ? <a href={d.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:underline">{d.name}<ExternalLink size={11} aria-hidden /></a> : d.name}</div><div className="mono text-[11.5px] text-faint">{d.file}</div></td>
                    <td className="px-3 py-3 text-muted">{d.used_for}</td>
                    <td className="px-5 py-3 text-end">{d.status ? <Prov status={d.status as "published"} /> : <span className="text-[12px] text-faint">n/a</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          ) : <p className="px-5 py-4 text-[13.5px] text-muted">{cov.isLoading ? "Loading…" : "Needs the API."}</p>}
        </Card>

        <Card title="Price inflators" sub="CPI, survey year to today">
          <ul className="space-y-2 text-[13.5px]">
            {Object.entries(m.inflators).map(([k, v]) => <li key={k} className="flex justify-between"><span className="text-muted">{k}</span><span className="num">×{v}</span></li>)}
          </ul>
        </Card>
        <Card title="Usage and plan" sub="Metered from stored runs this month. Plans carry no prices until they are validated in pilots.">
          {!usage.data ? <p className="text-sm text-muted">{api.isOffline ? "The API is offline." : usage.error ? "Usage could not be loaded." : "Loading…"}</p> : (
            <dl className="grid grid-cols-2 gap-y-1.5 text-sm">
              <dt className="text-muted">Plan</dt><dd>{usage.data.plan}</dd>
              <dt className="text-muted">Period</dt><dd>{usage.data.period}</dd>
              <dt className="text-muted">Runs</dt><dd className="num">{usage.data.runs}{usage.data.limits.runs_per_month != null && ` of ${usage.data.limits.runs_per_month}`}</dd>
              <dt className="text-muted">Agents simulated</dt><dd className="num">{usage.data.agents_simulated.toLocaleString()}</dd>
              <dt className="text-muted">LLM calls</dt><dd className="num">{usage.data.llm_calls.toLocaleString()}</dd>
              <dt className="text-muted">LLM cost</dt><dd>{usage.data.llm_cost_usd == null ? (usage.data.llm_calls ? "unknown" : "none") : `$${usage.data.llm_cost_usd}`}</dd>
              <dt className="text-muted">Reports</dt><dd className="num">{usage.data.reports}</dd>
              <dt className="text-muted">Agents per run limit</dt><dd>{usage.data.limits.max_agents ?? "no limit"}</dd>
            </dl>)}
        </Card>
      </div>
    </>
  );
}
