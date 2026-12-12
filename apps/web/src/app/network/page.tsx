"use client";
import "@xyflow/react/dist/style.css";
import { useEffect, useMemo, useState } from "react";
import { Controls, Handle, Position, ReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import { Pause, Play } from "lucide-react";
import type { Decision, Run } from "@ses/api-client";
import { Btn, Card, DEC_AR, DEC_COLOR, Loading, PageHeader, SimLabel } from "@/components/ui";
import { useRun } from "@/lib/run";

type AgentData = { label: string; color: string; size: number; dim: boolean; ring: string | null };

function AgentNode({ data }: NodeProps<Node<AgentData>>) {
  return (
    <div title={data.label} style={{
      width: data.size, height: data.size, borderRadius: "50%", background: data.color,
      opacity: data.dim ? 0.18 : 1, boxShadow: data.ring ? `0 0 0 3px ${data.ring}` : "0 0 0 1.5px white",
      transition: "background .4s, opacity .3s",
    }}>
      <Handle type="target" position={Position.Top} style={{ opacity: 0, top: "50%", left: "50%" }} />
      <Handle type="source" position={Position.Top} style={{ opacity: 0, top: "50%", left: "50%" }} />
    </div>
  );
}
const nodeTypes = { agent: AgentNode };

const STRATUM_LABEL: Record<string, string> = {};

export default function NetworkPage() {
  const q = useRun();
  if (!q.data) return <Loading q={q} />;
  return <Network run={q.data} key={q.data.run_id ?? "demo"} />;
}

function Network({ run }: { run: Run }) {
  const [vi, setVi] = useState(0);
  const v = run.variants[vi];
  const last = v.rounds.length - 1;
  const [round, setRound] = useState(last);
  const [sel, setSel] = useState<string | null>(null);
  const [community, setCommunity] = useState<string>("all");
  const [showFriends, setShowFriends] = useState(true);
  const [playing, setPlaying] = useState(false);
  const people = useMemo(() => Object.fromEntries(run.personas.map((p) => [p.id, p])), [run]);

  useEffect(() => {
    if (!playing) return;
    const t = setInterval(() => setRound((r) => (r >= last ? (setPlaying(false), r) : r + 1)), 1400);
    return () => clearInterval(t);
  }, [playing, last]);

  // Communities = survey strata (urban/rural x region), the grouping the persona generator samples from.
  const strata = useMemo(() => [...new Set(run.personas.map((p) => p.stratum))].sort(), [run]);
  const influenceCount = useMemo(() => {
    const c: Record<string, number> = {};
    v.rounds.forEach((r) => Object.values(r).forEach((x) => x.influenced_by.forEach((i) => (c[i] = (c[i] ?? 0) + 1))));
    return c;
  }, [v]);

  // Propagation path of the selected agent: everyone upstream through influenced_by, up to the chosen round.
  const path = useMemo(() => {
    if (!sel) return new Set<string>();
    const seen = new Set<string>([sel]);
    const stack: [string, number][] = [[sel, round]];
    while (stack.length) {
      const [id, r] = stack.pop()!;
      for (let k = r; k >= 1; k--) {
        for (const src of v.rounds[k]?.[id]?.influenced_by ?? []) {
          if (!seen.has(src)) { seen.add(src); stack.push([src, k - 1]); }
        }
      }
    }
    return seen;
  }, [sel, round, v]);

  const { nodes, edges } = useMemo(() => {
    const cols = Math.ceil(Math.sqrt(strata.length));
    const nodes: Node<AgentData>[] = [];
    strata.forEach((s, si) => {
      const members = run.personas.filter((p) => p.stratum === s);
      const cx = (si % cols) * 420, cy = Math.floor(si / cols) * 420;
      const rad = 40 + members.length * 7;
      members.forEach((p, i) => {
        const a = (2 * Math.PI * i) / members.length;
        const d = v.rounds[round]?.[p.id]?.decision as Decision | undefined;
        const dim = (community !== "all" && p.stratum !== community) || (sel !== null && !path.has(p.id));
        nodes.push({
          id: p.id, type: "agent", position: { x: cx + rad * Math.cos(a), y: cy + rad * Math.sin(a) },
          data: { label: `${p.name} (${p.id})`, color: d ? DEC_COLOR[d] : "#bbb", size: 14 + Math.min(18, (influenceCount[p.id] ?? 0) * 3), dim, ring: sel === p.id ? "#161616" : null },
        });
      });
    });
    const edges: Edge[] = [];
    if (showFriends) {
      const seen = new Set<string>();
      run.personas.forEach((p) => p.friends.forEach((f) => {
        const k = [p.id, f].sort().join("-");
        if (seen.has(k) || !people[f]) return;
        seen.add(k);
        edges.push({ id: "f" + k, source: p.id, target: f, type: "straight", style: { stroke: "#dcdcdc", strokeWidth: 0.6 } });
      }));
    }
    if (round >= 1) {
      Object.values(v.rounds[round] ?? {}).forEach((x) => x.influenced_by.forEach((src) => {
        const onPath = sel !== null && path.has(x.agent_id) && path.has(src);
        edges.push({
          id: `i${src}-${x.agent_id}`, source: src, target: x.agent_id, type: "straight", animated: true,
          style: { stroke: onPath ? "#171717" : "#9db5e8", strokeWidth: onPath ? 2.2 : 1.1, opacity: sel && !onPath ? 0.15 : 0.85 },
        });
      }));
    }
    return { nodes, edges };
  }, [run, v, round, strata, community, showFriends, sel, path, influenceCount, people]);

  const selP = sel ? people[sel] : null;
  const first = sel ? v.rounds[0]?.[sel] : null;
  const now = sel ? v.rounds[round]?.[sel] : null;
  const influences = sel ? Object.values(v.rounds[round] ?? {}).filter((x) => x.influenced_by.includes(sel)).map((x) => x.agent_id) : [];

  return (
    <>
      <PageHeader title="Social Network Explorer"
        sub="Who talked to whom, and how opinions moved over the word-of-mouth rounds. Clusters are survey strata; node size is how often an agent was cited as an influence; teal arrows are influence in the selected round."
        right={<SimLabel />} />
      <div role="tablist" className="mb-3 flex flex-wrap border-b border-line">
        {run.variants.map((x, i) => (
          <button key={x.brief.scenario_id} onClick={() => { setVi(i); setSel(null); }}
            role="tab" aria-selected={i === vi} className={`-mb-px border-b-2 px-3 py-2 text-[13px] ${i === vi ? "border-brand font-medium text-ink" : "border-transparent text-muted hover:text-ink"}`}>{x.brief.scenario_name}</button>
        ))}
      </div>
      <div className="mb-3 flex flex-wrap items-center gap-3 rounded-md border border-line bg-panel p-3 text-sm">
        <Btn onClick={() => { if (round >= last) setRound(0); setPlaying((p) => !p); }}>
          {playing ? <><Pause size={14} />Pause</> : <><Play size={14} />Replay rounds</>}
        </Btn>
        <span className="text-muted">Round</span>
        {v.rounds.map((_, r) => (
          <button key={r} onClick={() => { setPlaying(false); setRound(r); }}
            className={`num h-7 w-9 rounded-md border text-xs ${r === round ? "border-ink bg-ink text-white" : "border-line-strong hover:bg-bg"}`}>R{r}</button>
        ))}
        <select className="rounded-md border border-line px-2 py-1 text-xs" value={community} onChange={(e) => setCommunity(e.target.value)}>
          <option value="all">All communities</option>
          {strata.map((s) => <option key={s} value={s}>{STRATUM_LABEL[s] ?? s.replace(/_/g, " ")}</option>)}
        </select>
        <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={showFriends} onChange={(e) => setShowFriends(e.target.checked)} /> friendship ties</label>
        {sel && <button className="text-xs text-brand" onClick={() => setSel(null)}>clear selection</button>}
        <span className="ms-auto flex gap-3 text-xs">
          {(["interested", "maybe", "no"] as Decision[]).map((d) => <span key={d} className="flex items-center gap-1"><i className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: DEC_COLOR[d] }} />{d}</span>)}
        </span>
      </div>
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="h-[620px] overflow-hidden rounded-md border border-line bg-panel lg:col-span-8">
          <ReactFlow style={{ background: "#ffffff" }} nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView minZoom={0.2}
            nodesDraggable={false} nodesConnectable={false} onNodeClick={(_, n) => setSel(n.id)} onPaneClick={() => setSel(null)}>
            <Controls showInteractive={false} />
          </ReactFlow>
        </div>
        <div className="space-y-4 lg:col-span-4">
          {selP ? (
            <Card title={<span className="ar">{selP.name} <span className="text-xs font-normal text-muted">({selP.id}, synthetic)</span></span>}>
              <p className="text-xs text-muted">{selP.gender}, {selP.age} · <span className="ar">{selP.place}</span> · household {selP.hh_size} · {selP.internet ? "internet user" : "no internet"} · stratum {selP.stratum}</p>
              <div className="mt-3 grid grid-cols-2 gap-2 text-sm">
                {[["Initial (R0)", first], [`Now (R${round})`, now]].map(([l, r]) => {
                  const rr = r as typeof first;
                  return (
                    <div key={l as string} className="rounded-lg border border-line p-2">
                      <div className="text-[11px] text-muted">{l as string}</div>
                      {rr ? <>
                        <div className="font-semibold" style={{ color: DEC_COLOR[rr.decision] }}>{rr.decision} <span className="ar">({DEC_AR[rr.decision]})</span></div>
                        <div className="text-[11px] text-muted">intent {rr.intent}/5 · WTP {rr.wtp_egp} EGP</div>
                      </> : "—"}
                    </div>
                  );
                })}
              </div>
              {now && <p dir="rtl" className="ar mt-3 text-sm leading-relaxed">{now.reason}</p>}
              <div className="mt-3 text-sm">
                <div className="text-xs font-semibold text-muted">Influenced by (round {round})</div>
                {now?.influenced_by.length ? now.influenced_by.map((i) => (
                  <button key={i} className="ar me-2 text-brand underline" onClick={() => setSel(i)}>{people[i]?.name}</button>
                )) : <span className="text-xs text-muted">nobody this round</span>}
                <div className="mt-2 text-xs font-semibold text-muted">Influenced (round {round})</div>
                {influences.length ? influences.map((i) => (
                  <button key={i} className="ar me-2 text-brand underline" onClick={() => setSel(i)}>{people[i]?.name}</button>
                )) : <span className="text-xs text-muted">nobody this round</span>}
                <div className="mt-2 text-xs text-muted">Propagation path: {path.size - 1} upstream agents highlighted.</div>
              </div>
            </Card>
          ) : (
            <Card title="Click an agent">
              <p className="text-sm text-muted">Select a node to see its initial vs current opinion, who influenced it, whom it influenced, and the full upstream propagation path.</p>
            </Card>
          )}
          <Card title="Opinion change, first to final round">
            <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <tbody>
                {v.summary.transitions.filter((x) => x.from !== x.to).sort((a, b) => b.count - a.count).map((x) => (
                  <tr key={x.from + x.to} className="border-b border-line last:border-0">
                    <td className="py-1"><span style={{ color: DEC_COLOR[x.from] }}>{x.from}</span> → <span style={{ color: DEC_COLOR[x.to] }}>{x.to}</span></td>
                    <td className="text-end tabular-nums">{x.count} agents</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
            <p className="mt-2 text-[11px] text-muted">derived · social model {String(run.versions.social_model)}: {v.summary.herding.method}</p>
          </Card>
        </div>
      </div>
    </>
  );
}
