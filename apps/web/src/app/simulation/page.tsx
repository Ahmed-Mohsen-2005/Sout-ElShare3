"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Pause, Play, RotateCcw, SkipForward, StepForward } from "lucide-react";
import type { Decision, Reaction, Run } from "@ses/api-client";
import { Btn, Card, Prov, DEC_AR, DEC_TEXT, DEC_COLOR, Loading, PageHeader, SimLabel } from "@/components/ui";
import { useRun } from "@/lib/run";
import { interestOf, personaMap, statedIntentSeries } from "@/lib/derive";

type Ev = Reaction & { idx: number };

function objectionLabels(run: Run) {
  const m: Record<string, string> = {};
  run.variants.forEach((v) => v.summary.objections.forEach((o) => (m[o.key] = o.label)));
  return m;
}

const TILE: Record<Decision, { bg: string; border: string }> = {
  interested: { bg: "#e9f6ef", border: "#a8dcc0" },
  maybe: { bg: "#f5f5f5", border: "#d6d6d6" },
  no: { bg: "#fdecec", border: "#f4b9bb" },
};

export default function ControlRoom() {
  const q = useRun();
  if (!q.data) return <Loading q={q} />;
  return <Room run={q.data} key={q.data.run_id ?? "demo"} />;
}

function Room({ run }: { run: Run }) {
  const [vi, setVi] = useState(0);
  const [pos, setPos] = useState(0); // number of revealed events
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(12); // events per second
  const [sel, setSel] = useState<string | null>(null);
  const v = run.variants[vi];
  const people = useMemo(() => personaMap(run), [run]);
  const ids = useMemo(() => run.personas.map((p) => p.id), [run]);
  const objLabel = useMemo(() => objectionLabels(run), [run]);

  // Event stream: every agent's reaction, round by round (replay of the stored run, seeded).
  const events: Ev[] = useMemo(() => {
    const out: Ev[] = [];
    v.rounds.forEach((r) => ids.forEach((id) => r[id] && out.push({ ...r[id], idx: out.length })));
    return out;
  }, [v, ids]);
  const n = ids.length;
  const total = events.length;
  const cur = events[Math.max(0, pos - 1)];
  const round = pos === 0 ? 0 : cur.round;

  useEffect(() => { setPos(0); setPlaying(false); }, [vi]);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  useEffect(() => {
    if (!playing) return;
    timer.current = setInterval(() => setPos((p) => {
      if (p >= total) { setPlaying(false); return p; }
      return p + 1;
    }), 1000 / speed);
    return () => { if (timer.current) clearInterval(timer.current); };
  }, [playing, speed, total]);

  // Current state of each agent: latest revealed reaction.
  const state: Record<string, Reaction> = {};
  for (let i = 0; i < pos; i++) state[events[i].agent_id] = events[i];
  const roundRevealed = events.slice(0, pos).filter((e) => e.round === round);
  const shown = Object.values(state);
  const m = (f: (r: Reaction) => boolean) => (shown.length ? Math.round((100 * shown.filter(f).length) / shown.length) : null);
  const price = v.brief.price;
  const statedSeries = statedIntentSeries(v.summary.herding.per_round);
  const metrics = {
    interest: m(interestOf),
    intent: m((r) => r.intent >= 4),
    accept: m((r) => r.wtp_egp >= price),
  };
  const objections = Object.entries(
    shown.filter((r) => r.objection && r.objection !== "none").reduce<Record<string, number>>((a, r) => ((a[r.objection] = (a[r.objection] ?? 0) + 1), a), {}),
  ).sort((a, b) => b[1] - a[1]).slice(0, 5);
  const influence = Object.entries(
    events.slice(0, pos).flatMap((e) => e.influenced_by).reduce<Record<string, number>>((a, id) => ((a[id] = (a[id] ?? 0) + 1), a), {}),
  ).sort((a, b) => b[1] - a[1]).slice(0, 5);
  const feed = events.slice(Math.max(0, pos - 14), pos).reverse();
  const finishRound = () => {
    const i = events.findIndex((e) => e.round > round && e.idx >= pos);
    setPos(i === -1 ? total : i);
  };

  return (
    <>
      <PageHeader title="Live Simulation Control Room"
        sub={<>Replay of the stored, seeded run: <b>{v.brief.product}</b> in {v.brief.city}. Each dot is a synthetic household agent; word-of-mouth rounds follow the explicit social model ({String(run.versions.social_model)}).</>}
        right={<SimLabel />} />

      <div role="tablist" className="mb-4 flex flex-wrap border-b border-line">
        {run.variants.map((x, i) => (
          <button key={x.brief.scenario_id} onClick={() => setVi(i)}
            role="tab" aria-selected={i === vi} className={`-mb-px border-b-2 px-3 py-2 text-[13px] ${i === vi ? "border-brand font-medium text-ink" : "border-transparent text-muted hover:text-ink"}`}>
            {x.brief.scenario_name}
          </button>
        ))}
      </div>

      <div className="mb-6 flex flex-wrap items-center gap-2 rounded-lg border border-line bg-panel p-3 shadow-card">
        <Btn variant="ghost" onClick={() => setPlaying((p) => !p)} disabled={pos >= total && !playing}>
          {playing ? <><Pause size={14} /> Pause</> : <><Play size={14} /> {pos === 0 ? "Start" : "Resume"}</>}
        </Btn>
        <Btn variant="ghost" onClick={() => { setPlaying(false); setPos((p) => Math.min(total, p + 1)); }}>
          <StepForward size={14} /> Step agent
        </Btn>
        <Btn variant="ghost" onClick={() => { setPlaying(false); finishRound(); }}>
          <SkipForward size={14} /> Finish round
        </Btn>
        <Btn variant="ghost" onClick={() => { setPos(0); setPlaying(true); }}>
          <RotateCcw size={14} /> Replay
        </Btn>
        <label className="ms-2 flex items-center gap-2 text-xs text-muted">speed
          <input type="range" min={2} max={60} value={speed} onChange={(e) => setSpeed(Number(e.target.value))} />
        </label>
        <div className="ms-auto flex items-center gap-4 text-sm">
          <span>Round <b className="num text-ink">{round}</b> / {v.rounds.length - 1}
            <span className="ms-1 text-xs text-faint">({round === 0 ? "first reactions" : "word of mouth"})</span></span>
          <span className="tabular-nums text-muted">{pos}/{total} reactions</span>
          <span className="text-xs text-faint">LLM calls {run.llm_calls} · engine {run.engine}</span>
        </div>
        <div className="h-1 w-full overflow-hidden rounded-sm bg-line">
          <div className="h-full bg-brand transition-all" style={{ width: `${(100 * pos) / total}%` }} />
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-3">
          <Metric label="Interest" value={metrics.interest} color="#0062d1" method={v.summary.measures.interest_pct.method} />
          <Metric label="Stated intent (would buy, ≥ 4/5)" value={metrics.intent} color={DEC_COLOR.interested} />
          <Metric label={`Price acceptance (WTP ≥ ${price} EGP)`} value={metrics.accept} color="#b28600" />
          <Card title="Stated intent by round (≥ 4/5)">
            <div className="flex h-24 items-end gap-2">
              {v.summary.herding.per_round.map((h, k) => { const val = statedSeries[k]; return (
                <div key={h.round} className="flex flex-1 flex-col items-center gap-1">
                  <div className="w-full rounded-t" title={`stated intent ${val}%`}
                    style={{ height: `${Math.max(4, val * 2)}px`, background: h.round <= round && pos > 0 ? DEC_COLOR.interested : "#c6c6c6" }} />
                  <span className="text-[10px] text-muted">R{h.round}</span>
                </div>
              ); })}
            </div>
            <p className="mt-2 text-[11px] text-muted">derived · herding check: diversity drop {v.summary.herding.diversity_drop_pct}% {v.summary.herding.flag ? "(flagged)" : "(no collapse)"}</p>
          </Card>
        </div>

        <Card className="lg:col-span-5" title={<>Agents <span className="font-normal text-muted">· click one</span></>}
          right={<Legend />}>
          <div className="flex flex-wrap gap-2">
            {ids.map((id) => {
              const r = state[id];
              const justNow = cur && cur.agent_id === id && pos > 0;
              return (
                <button key={id} onClick={() => setSel(id)} title={`${people[id]?.name} (${id})`}
                  aria-label={`${people[id]?.name ?? id}: ${r ? r.decision : "waiting"}`}
                  className={`relative grid h-7 w-7 place-items-center rounded-full border transition-colors duration-300 ${sel === id ? "ring-2 ring-ink ring-offset-2" : ""}`}
                  style={{ background: r ? TILE[r.decision].bg : "#fafafa", borderColor: r ? TILE[r.decision].border : "#e5e5e5" }}>
                  <span aria-hidden className="h-2.5 w-2.5 rounded-full transition-colors duration-300" style={{ background: r ? DEC_COLOR[r.decision] : "#e5e5e5" }} />
                  {justNow && <motion.span layoutId="pulse" className="absolute -inset-1 rounded-full ring-2 ring-brand" />}
                </button>
              );
            })}
          </div>
          {sel && <AgentPanel run={run} vi={vi} id={sel} upTo={round} onClose={() => setSel(null)} />}
        </Card>

        <Card className="lg:col-span-4" title="Agent activity (Egyptian Arabic, simulated)">
          <div className="h-[420px] space-y-2 overflow-y-auto pe-1">
            <AnimatePresence initial={false}>
              {feed.map((e) => {
                const p = people[e.agent_id];
                return (
                  <motion.div key={`${e.idx}`} initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }}
                    className="cursor-pointer rounded-lg border border-line bg-panel p-3 transition-colors hover:border-line-strong" onClick={() => setSel(e.agent_id)}>
                    <div className="flex items-center justify-between text-[11px] text-muted">
                      <span><b className="text-ink ar">{p?.name}</b> · {p?.age} · {p?.urban ? "urban" : "rural"} · R{e.round}</span>
                      <span className="ar rounded-full px-2 text-[11px] font-medium" style={{ background: TILE[e.decision].bg, color: DEC_TEXT[e.decision] }}>{DEC_AR[e.decision]}</span>
                    </div>
                    <p dir="rtl" className="ar mt-1 text-sm leading-relaxed">{e.reason}</p>
                    {e.influenced_by.length > 0 && (
                      <p className="mt-1 text-[11px] text-brand">influenced by {e.influenced_by.map((i) => people[i]?.name ?? i).join("، ")}</p>
                    )}
                  </motion.div>
                );
              })}
            </AnimatePresence>
            {pos === 0 && <p className="p-6 text-center text-sm text-muted">Press Start to replay the simulation.</p>}
          </div>
        </Card>

        <Card className="lg:col-span-6" title="Top objections (agents shown so far)">
          {objections.length ? objections.map(([k, c]) => (
            <div key={k} className="mb-2">
              <div className="flex justify-between text-sm"><span className="ar">{objLabel[k] ?? k}</span><span className="tabular-nums text-muted">{c}</span></div>
              <div className="h-1.5 rounded bg-line"><div className="h-full rounded bg-no" style={{ width: `${(100 * c) / n}%` }} /></div>
            </div>
          )) : <p className="text-sm text-muted">No objections yet.</p>}
        </Card>
        <Card className="lg:col-span-6" title="Influential nodes (cited as influence)">
          {influence.length ? influence.map(([id, c]) => (
            <button key={id} onClick={() => setSel(id)} className="mb-1.5 flex w-full items-center justify-between rounded-lg border border-line px-3 py-1.5 text-sm hover:bg-bg">
              <span className="ar">{people[id]?.name} <span className="text-xs text-muted">({id})</span></span>
              <span className="text-xs text-muted">{c} mentions</span>
            </button>
          )) : <p className="text-sm text-muted">Influence appears from round 1 (word of mouth).</p>}
          <p className="mt-2 text-[11px] text-muted">{roundRevealed.length} reactions in round {round} so far. Logs: {run.llm_fallbacks} LLM fallbacks{run.llm_first_error ? `, first error: ${run.llm_first_error}` : ""}.</p>
        </Card>
      </div>
    </>
  );
}

function Metric({ label, value, color, method }: { label: string; value: number | null; color: string; method?: string }) {
  return (
    <div className="rounded-lg border border-line bg-panel px-5 py-4 shadow-card">
      <div className="flex justify-between gap-2 text-[13px] font-medium text-muted"><span title={method}>{label}</span><Prov status="derived" source={method} /></div>
      <div className="num mt-2.5 text-[30px] font-semibold leading-none tracking-[-0.03em]">{value ?? "—"}{value !== null && "%"}</div>
      <div className="mt-3 h-1.5 rounded-full bg-subtle"><motion.div className="h-full rounded-full" style={{ background: color }} animate={{ width: `${value ?? 0}%` }} /></div>
    </div>
  );
}

function Legend() {
  return (
    <div className="flex gap-2 text-[11px]">
      {(["interested", "maybe", "no"] as Decision[]).map((d) => (
        <span key={d} className="flex items-center gap-1"><i className="inline-block h-2 w-2 rounded-full" style={{ background: DEC_COLOR[d] }} />{d}</span>
      ))}
    </div>
  );
}

export function AgentPanel({ run, vi, id, upTo, onClose }: { run: Run; vi: number; id: string; upTo?: number; onClose: () => void }) {
  const p = run.personas.find((x) => x.id === id);
  const v = run.variants[vi];
  if (!p) return null;
  const hist = v.rounds.map((r) => r[id]).filter((r) => r && (upTo === undefined || r.round <= upTo));
  return (
    <div className="mt-4 rounded-md border border-brand/30 bg-bg p-3">
      <div className="flex items-start justify-between">
        <div>
          <div className="ar font-semibold">{p.name} <span className="text-xs font-normal text-muted">({p.id}, synthetic persona)</span></div>
          <div className="text-xs text-muted">{p.gender}, {p.age} · <span className="ar">{p.occupation}</span> · household {p.hh_size} · quintile {p.quintile} · {p.internet ? "uses internet" : "no internet"}</div>
        </div>
        <button onClick={onClose} className="text-xs text-muted">close</button>
      </div>
      <ol className="mt-2 space-y-1.5">
        {hist.map((r) => (
          <li key={r.round} className="text-sm">
            <span className="me-2 rounded-full px-2 text-[11px] font-medium" style={{ background: TILE[r.decision].bg, color: DEC_TEXT[r.decision] }}>R{r.round} {r.decision}</span>
            <span className="text-xs text-muted">intent {r.intent}/5 · WTP {r.wtp_egp} EGP</span>
            <p dir="rtl" className="ar text-sm">{r.reason}</p>
            {r.influenced_by.length > 0 && <p className="text-[11px] text-brand">← {r.influenced_by.map((i) => run.personas.find((x) => x.id === i)?.name ?? i).join("، ")}</p>}
          </li>
        ))}
      </ol>
    </div>
  );
}
