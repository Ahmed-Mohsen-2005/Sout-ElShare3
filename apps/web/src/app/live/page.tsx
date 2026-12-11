"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Check, CircleDashed, FileText, Loader2, Play, Sparkles, Square, X } from "lucide-react";
import type { V1 } from "@ses/api-client";
import { Badge, Btn, Card, DEC_AR, DEC_COLOR, DEC_TEXT, PageHeader, SimLabel } from "@/components/ui";
import { api, useApiStatus } from "@/lib/api";
import { WAITING_TIP } from "@/components/WarmupBanner";
import { t, useLang } from "@/lib/i18n";
import { readPrefs } from "@/lib/prefs";
import { useRunId } from "@/lib/run";
import { useQueryClient } from "@tanstack/react-query";
import type { Decision } from "@ses/api-client";

const SAMPLE = "تطبيق توصيل بقالة في المنصورة، رسوم التوصيل 10 جنيه للطلب. قارن مع 5 جنيه.";

const NODE_LABEL: Record<string, [string, string]> = {
  brief: ["Brief understood", "فهم الطلب"],
  study_design: ["Study designed", "تصميم الدراسة"],
  user_approval: ["Your approval", "موافقتك"],
  population_sampling: ["Population sampled", "سحب العينة"],
  persona_construction: ["Personas built", "بناء الشخصيات"],
  individual_simulation: ["First reactions", "أول رد فعل"],
  social_rounds: ["Word of mouth", "كلام الناس"],
  scenario_comparison: ["Scenarios compared", "مقارنة السيناريوهات"],
  statistical_analysis: ["Statistics", "التحليل الإحصائي"],
  trust_checks: ["Trust checks", "فحوص الثقة"],
  decision_report: ["Decision report", "تقرير القرار"],
};

const TILE: Record<Decision, { bg: string; border: string }> = {
  interested: { bg: "#e9f6ef", border: "#a8dcc0" },
  maybe: { bg: "#f5f5f5", border: "#d6d6d6" },
  no: { bg: "#fdecec", border: "#f4b9bb" },
};

type Reacted = { seq: number; scenario: string; round: number; persona: string; name: string; decision: Decision; intent: number; reason: string; influenced_by: string[] };

export default function LiveRun() {
  const { lang } = useLang();
  const [text, setText] = useState(SAMPLE);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [state, setState] = useState<V1.PipelineState | null>(null);
  const [design, setDesign] = useState<V1.StudyDesign | null>(null);
  const [scenarios, setScenarios] = useState<V1.Scenario[]>([]);
  const [engine, setEngine] = useState<"rules" | "auto">("rules");
  const [reviewed, setReviewed] = useState(false);  // flagged briefs (M1-17) need a person's acknowledged review
  useEffect(() => { const p = readPrefs(); setEngine(p.engine); setSpeed(p.replaySpeed); }, []);
  const [events, setEvents] = useState<V1.RunEvent[]>([]); // everything received
  const [shown, setShown] = useState(0); // how many are revealed (paced for people watching)
  const [speed, setSpeed] = useState(80);
  const [tab, setTab] = useState(0);
  const es = useRef<EventSource | null>(null);

  const studyId = state?.study_id;
  const runId = state?.run_id ?? null;

  // Poll the pipeline while it is running.
  useEffect(() => {
    if (!studyId || state?.status !== "running") return;
    const h = setInterval(async () => {
      try { setState(await api.v1.pipeline(studyId)); } catch { /* keep polling */ }
    }, 1200);
    return () => clearInterval(h);
  }, [studyId, state?.status]);

  // Follow the run's Server-Sent Events.
  useEffect(() => {
    if (!runId || es.current) return;
    const src = new EventSource(api.v1.eventsUrl(runId));
    es.current = src;
    const on = (m: MessageEvent) => { try { const e = JSON.parse(m.data) as V1.RunEvent; setEvents((x) => [...x, e]); } catch { /* ignore */ } };
    ["run_started", "agent_reacted", "round_completed", "scenario_completed", "run_completed", "run_failed", "run_cancelled", "log"].forEach((k) => src.addEventListener(k, on));
    src.addEventListener("run_completed", () => src.close());
    src.addEventListener("run_failed", () => src.close());
    src.addEventListener("run_cancelled", () => src.close());
    return () => { src.close(); es.current = null; };
  }, [runId]);

  // Reveal received events at a pace people can follow (a rules run arrives all at once).
  useEffect(() => {
    if (shown >= events.length) return;
    const h = setTimeout(() => setShown((s) => Math.min(events.length, s + Math.max(1, Math.round(speed / 20)))), 1000 / Math.min(speed, 20));
    return () => clearTimeout(h);
  }, [shown, events.length, speed]);

  const visible = events.slice(0, shown);
  const reacted: Reacted[] = useMemo(() => visible.filter((e) => e.type === "agent_reacted").map((e) => {
    const p = (e.payload ?? {}) as Record<string, unknown>;
    return { seq: e.seq, scenario: e.scenario_id ?? "", round: e.round_number ?? 0, persona: e.persona_id ?? "", name: String(p.name ?? e.persona_id), decision: p.decision as Decision, intent: Number(p.intent), reason: String(p.reason ?? ""), influenced_by: (p.influenced_by as string[]) ?? [] };
  }), [visible]);
  const done = visible.some((e) => e.type === "run_completed");
  const qc = useQueryClient();
  const { setRunId } = useRunId();
  useEffect(() => {
    if (!done) return;
    qc.fetchQuery({ queryKey: ["runs"], queryFn: () => api.runs(), staleTime: 0 }).then((rs) => {
      if (rs.length) setRunId(Math.max(...rs.map((r) => r.id)));
    }).catch(() => {});
  }, [done]); // eslint-disable-line react-hooks/exhaustive-deps
  const failed = visible.find((e) => e.type === "run_failed");

  const scen = scenarios[tab];
  const agents = useMemo(() => {
    const m = new Map<string, Reacted>();
    reacted.filter((r) => r.scenario === scen?.id).forEach((r) => m.set(r.persona, r));
    return m;
  }, [reacted, scen?.id]);
  const roundNow = Math.max(0, ...reacted.filter((r) => r.scenario === scen?.id).map((r) => r.round));
  const mix = useMemo(() => {
    const c = { interested: 0, maybe: 0, no: 0 } as Record<Decision, number>;
    agents.forEach((r) => { c[r.decision] += 1; });
    return c;
  }, [agents]);
  const n = design?.proposed_sample_size ?? 0;

  async function step<T>(label: string, f: () => Promise<T>) {
    setBusy(label); setErr(null);
    try { return await f(); } catch (e) { setErr(String((e as Error).message ?? e)); return undefined; } finally { setBusy(null); }
  }

  async function startDesign() {
    const st = await step("design", () => api.v1.startPipeline(text));
    if (!st) return;
    setEvents([]); setShown(0); setTab(0);
    setState(st);
    const [d, sc] = await Promise.all([api.v1.design(st.study_id), api.v1.scenarios(st.study_id)]);
    setDesign(d); setScenarios(sc);
  }

  async function approveAndRun() {
    if (!studyId) return;
    await step("run", async () => {
      await api.v1.approve(studyId, { review_acknowledged: reviewed });
      setState(await api.v1.resume(studyId, engine, readPrefs().seed));
      setState((s) => s && { ...s, status: "running" });
    });
  }

  const flaggedBrief = (state?.warnings ?? []).find((w) => w.startsWith("Flagged for human review"));
  const nodes: V1.NodeRecord[] = state?.nodes ?? Object.keys(NODE_LABEL).map((k) => ({ node: k, status: "pending" }));
  const apiStatus = useApiStatus();
  const offline = apiStatus === "offline";
  const waking = apiStatus === "waking";
  const waitTip = waking ? t(lang, WAITING_TIP.en, WAITING_TIP.ar) : undefined;

  return (
    <>
      <PageHeader title={t(lang, "Live Run", "تشغيل مباشر")}
        sub="From a one-line idea to a decision report: the study designer proposes a plan, you approve it, and the simulation streams in as it runs."
        right={<SimLabel />} />
      {offline && <div className="mb-6 rounded-lg border border-[#fde2bf] bg-[#fff4e5] p-4 text-[13.5px] text-accent">The API is offline. Live runs need the backend; the rest of the app still works on the cached demo run.</div>}

      <div className="grid gap-6 xl:grid-cols-[240px_minmax(0,1fr)]">
        {/* Pipeline steps: the orchestrator's explicit, saved state. */}
        <Card title={t(lang, "Pipeline", "خطوات التشغيل")} flush className="self-start">
          <ol className="p-3">
            {nodes.map((nd, i) => {
              const s = nd.status ?? "pending";
              return (
                <li key={nd.node} className="relative flex gap-3 px-2 py-2">
                  {i < nodes.length - 1 && <span aria-hidden className="absolute start-[19px] top-8 h-[calc(100%-16px)] w-px bg-line" />}
                  <span className={`relative z-10 grid h-[22px] w-[22px] shrink-0 place-items-center rounded-full border ${s === "done" ? "border-[#a8dcc0] bg-[#e9f6ef] text-yes" : s === "running" ? "border-[#d2e3fa] bg-brand-soft text-brand" : s === "waiting" ? "border-[#fde2bf] bg-[#fff4e5] text-accent" : s === "failed" ? "border-[#f4b9bb] bg-[#fdecec] text-no" : "border-line bg-panel text-faint"}`}>
                    {s === "done" ? <Check size={12} strokeWidth={2.5} /> : s === "running" ? <Loader2 size={12} className="animate-spin" /> : s === "failed" ? <X size={12} /> : <CircleDashed size={12} />}
                  </span>
                  <div className="min-w-0">
                    <div className={`text-[13px] ${s === "pending" ? "text-muted" : "font-medium"} ${lang === "ar" ? "ar" : ""}`}>{(NODE_LABEL[nd.node] ?? [nd.node, nd.node])[lang === "ar" ? 1 : 0]}</div>
                    {nd.detail && <div className="mt-0.5 line-clamp-2 text-[11.5px] text-faint">{nd.detail}</div>}
                  </div>
                </li>
              );
            })}
          </ol>
        </Card>

        <div className="min-w-0 space-y-6">
          {/* 1. Idea */}
          <Card title={t(lang, "1 · Your idea", "١ · فكرتك")} sub="Egyptian Arabic, English or Franco. The brief agent extracts the offer and the comparison.">
            <textarea dir="auto" value={text} onChange={(e) => setText(e.target.value)}
              className="ar h-20 w-full rounded-md border border-line bg-panel px-3 py-2 text-[14px] shadow-card outline-none hover:border-line-strong focus:border-brand focus:ring-3 focus:ring-brand/15" />
            <div className="mt-3 flex items-center gap-3">
              <Btn onClick={startDesign} disabled={!!busy || offline || waking || text.trim().length < 3} title={waitTip}>
                {busy === "design" ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />} Design the study
              </Btn>
              {err && <span className="text-[13px] text-no">{err}</span>}
            </div>
          </Card>

          {/* 2. Plan for approval */}
          {design && (
            <Card title={t(lang, "2 · Proposed plan", "٢ · الخطة المقترحة")} sub="Nothing runs until you approve. Hypotheses are proposals, not findings."
              right={state?.status === "awaiting_approval" ? <Badge tone="amber">Awaiting approval</Badge> : <Badge tone="green">Approved</Badge>}>
              <div className="grid gap-6 md:grid-cols-2">
                <div>
                  <div className="text-[12px] font-medium text-faint">Scenarios</div>
                  <ul className="mt-2 divide-y divide-line rounded-lg border border-line">
                    {scenarios.map((s) => (
                      <li key={s.id} className="flex items-center justify-between gap-3 px-3 py-2.5 text-[13.5px]">
                        <span className="flex min-w-0 items-center gap-2"><span dir="auto" className="truncate">{s.name}</span>{s.is_baseline && <Badge>baseline</Badge>}</span>
                        <span className="num shrink-0 font-semibold">{s.offer.price} EGP</span>
                      </li>
                    ))}
                  </ul>
                  <div className="mt-4 text-[12px] font-medium text-faint">Sample</div>
                  <p className="mt-1 text-[13.5px]"><b className="num">{design.proposed_sample_size}</b> simulated households · {design.rounds ?? 3} word-of-mouth rounds</p>
                  <p className="mt-1 text-[12.5px] text-muted">{design.sample_size_rationale}</p>
                </div>
                <div>
                  <div className="text-[12px] font-medium text-faint">Research questions</div>
                  <ul className="mt-2 space-y-1.5 text-[13.5px]">{design.research_questions.map((q) => <li key={q} dir="auto" className="flex gap-2"><span aria-hidden className="mt-2 h-1 w-1 shrink-0 rounded-full bg-faint" />{q}</li>)}</ul>
                  <div className="mt-4 text-[12px] font-medium text-faint">Hypotheses</div>
                  <ul className="mt-2 space-y-1.5 text-[13.5px]">{design.hypotheses.map((h) => <li key={h.text} className="flex items-start gap-2"><Badge tone="gray">proposed</Badge><span dir="auto">{h.text}</span></li>)}</ul>
                </div>
              </div>
              {state?.warnings?.length ? <ul className="mt-5 space-y-1 border-t border-line pt-4 text-[12.5px] text-accent">{state.warnings.map((w) => <li key={w}>{w}</li>)}</ul> : null}
              {state?.status === "awaiting_approval" && (
                <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-line pt-4">
                  <label className="flex items-center gap-2 text-[13px] text-muted">Engine
                    <select value={engine} onChange={(e) => setEngine(e.target.value as "rules" | "auto")} className="h-8 rounded-md border border-line bg-panel px-2 text-[13px] shadow-card">
                      <option value="rules">rules (free, instant)</option>
                      <option value="auto">auto (LLM agents if a key is set)</option>
                    </select>
                  </label>
                  {flaggedBrief && (
                    <label className="flex items-start gap-2 text-[12.5px]"><input type="checkbox" className="mt-0.5" checked={reviewed} onChange={(e) => setReviewed(e.target.checked)} />
                      A person has reviewed this flagged brief ({flaggedBrief.replace("Flagged for human review: ", "")}).</label>)}
                  <Btn onClick={approveAndRun} disabled={!!busy || waking || (!!flaggedBrief && !reviewed)} title={waitTip}>{busy === "run" ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} Approve and run</Btn>
                </div>
              )}
            </Card>
          )}

          {/* 3. Live run */}
          {runId && (
            <Card flush title={<>{t(lang, "3 · Live run", "٣ · التشغيل المباشر")} <span className="mono text-[11.5px] font-normal text-faint">{runId}</span></>}
              right={done ? <Badge tone="green">Completed</Badge> : failed ? <Badge tone="red">Failed</Badge> : <Badge tone="blue"><Loader2 size={11} className="animate-spin" /> Streaming</Badge>}>
              <div className="flex flex-wrap items-center gap-4 border-b border-line px-5 py-3 text-[13px]">
                <div role="tablist" className="flex flex-wrap gap-1">
                  {scenarios.map((s, i) => (
                    <button key={s.id} role="tab" aria-selected={i === tab} onClick={() => setTab(i)} dir="auto"
                      className={`h-8 rounded-md px-3 ${i === tab ? "bg-subtle font-medium text-ink ring-1 ring-line" : "text-muted hover:text-ink"}`}>{s.name}</button>
                  ))}
                </div>
                <label className="ms-auto flex items-center gap-2 text-muted">speed <input type="range" min={5} max={200} value={speed} onChange={(e) => setSpeed(Number(e.target.value))} /></label>
                <span className="num text-muted">{shown}/{events.length} events</span>
                {!done && !failed && <Btn variant="ghost" onClick={() => api.v1.cancel(runId)}><Square size={12} /> Cancel</Btn>}
              </div>
              <div className="grid 2xl:grid-cols-[minmax(0,1fr)_380px] lg:grid-cols-[minmax(0,1fr)_320px]">
                <div className="p-5">
                  <div className="mb-4 flex flex-wrap items-end gap-6">
                    <div><div className="text-[12px] text-faint">Round</div><div className="num text-[26px] font-semibold leading-none">{roundNow}<span className="text-[15px] text-faint"> / {design?.rounds ?? 3}</span></div></div>
                    {(["interested", "maybe", "no"] as Decision[]).map((d) => (
                      <div key={d}><div className="text-[12px] text-faint">{d}</div><div className="num text-[26px] font-semibold leading-none" style={{ color: DEC_TEXT[d] }}>{agents.size ? Math.round((100 * mix[d]) / agents.size) : 0}%</div></div>
                    ))}
                    <div className="text-[12px] text-faint">{agents.size}/{n} agents reacted</div>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {Array.from({ length: n }, (_, i) => `A-${String(i + 1).padStart(3, "0")}`).map((id) => {
                      const r = agents.get(id);
                      return (
                        <span key={id} title={r ? `${r.name}: ${r.decision}` : id}
                          className="grid h-6 w-6 place-items-center rounded-full border transition-colors duration-300"
                          style={{ background: r ? TILE[r.decision].bg : "#fafafa", borderColor: r ? TILE[r.decision].border : "#e5e5e5" }}>
                          <span className="h-2 w-2 rounded-full transition-colors duration-300" style={{ background: r ? DEC_COLOR[r.decision] : "#e5e5e5" }} />
                        </span>
                      );
                    })}
                  </div>
                  {done && state?.report_id && (
                    <div className="mt-6 flex flex-wrap items-center gap-3 rounded-lg border border-line bg-subtle p-4">
                      <FileText size={16} aria-hidden />
                      <span className="text-[13.5px]">The decision report is ready.</span>
                      <a href={api.v1.reportUrl(state.report_id)} target="_blank" rel="noreferrer" className="ms-auto inline-flex h-8 items-center rounded-md bg-ink px-3 text-[13px] font-medium text-white hover:bg-[#383838]">Open report</a>
                    </div>
                  )}
                  {failed && <p className="mt-4 text-[13px] text-no">{String((failed.payload as Record<string, unknown>)?.error ?? "Run failed")}</p>}
                </div>
                <div className="border-line lg:border-s">
                  <div className="border-b border-line px-5 py-3 text-[13px] font-medium">Agent activity <span className="font-normal text-faint">· Egyptian Arabic, simulated</span></div>
                  <div className="h-[440px] space-y-2 overflow-y-auto p-4">
                    <AnimatePresence initial={false}>
                      {reacted.filter((r) => r.scenario === scen?.id).slice(-25).reverse().map((r) => (
                        <motion.div key={r.seq} initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} className="rounded-lg border border-line bg-panel p-3">
                          <div className="flex items-center justify-between gap-2 text-[11.5px] text-faint">
                            <span><b className="ar font-medium text-ink">{r.name}</b> · R{r.round}</span>
                            <span className="ar rounded-full px-2 font-medium" style={{ background: TILE[r.decision].bg, color: DEC_TEXT[r.decision] }}>{DEC_AR[r.decision]}</span>
                          </div>
                          <p dir="rtl" className="ar mt-1 text-[13.5px]">{r.reason}</p>
                          {r.influenced_by.length > 0 && <p className="mt-1 text-[11.5px] text-brand">influenced by {r.influenced_by.length} neighbour{r.influenced_by.length > 1 ? "s" : ""}</p>}
                        </motion.div>
                      ))}
                    </AnimatePresence>
                  </div>
                </div>
              </div>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
