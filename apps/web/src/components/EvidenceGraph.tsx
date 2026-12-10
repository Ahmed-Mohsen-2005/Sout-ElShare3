"use client";
import "@xyflow/react/dist/style.css";
import { useMemo } from "react";
import { Controls, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import type { Provenance, Run } from "@ses/api-client";
import { bestVariant } from "@/lib/derive";

type EvData = { title: string; body: string; kind: "decision" | "evidence" | "input" | "model"; status?: Provenance };

const KIND_STYLE: Record<EvData["kind"], string> = {
  decision: "border-brand bg-brand text-white",
  evidence: "border-sky-300 bg-sky-50",
  model: "border-violet-300 bg-violet-50",
  input: "border-emerald-300 bg-emerald-50",
};
const STATUS_TXT: Record<Provenance, string> = { published: "published", derived: "derived", assumption: "assumption", missing: "missing" };

function EvNode({ data }: NodeProps<Node<EvData>>) {
  return (
    <div className={`w-56 rounded-lg border-2 px-3 py-2 text-xs shadow-sm ${KIND_STYLE[data.kind]} ${data.status === "assumption" ? "!border-amber-400 !bg-amber-50" : ""} ${data.status === "missing" ? "!border-rose-300 !bg-rose-50" : ""}`}>
      <Handle type="target" position={Position.Left} style={{ opacity: 0 }} />
      <div className="flex items-center justify-between gap-2 font-semibold">
        <span>{data.title}</span>
        {data.status && <span className="rounded bg-white/70 px-1 text-[9px] uppercase text-ink">{STATUS_TXT[data.status]}</span>}
      </div>
      <div className="mt-0.5 leading-snug opacity-90">{data.body}</div>
      <Handle type="source" position={Position.Right} style={{ opacity: 0 }} />
    </div>
  );
}
const nodeTypes = { ev: EvNode };

/** Decision Evidence Graph: inputs → models → evidence → recommendation, all read from the run. */
export function EvidenceGraph({ run, vi }: { run: Run; vi?: number }) {
  const { nodes, edges } = useMemo(() => {
    const b = vi ?? bestVariant(run);
    const v = run.variants[b];
    const s = v.summary;
    const nodes: Node<EvData>[] = [];
    const edges: Edge[] = [];
    const add = (id: string, x: number, y: number, d: EvData) => nodes.push({ id, type: "ev", position: { x, y }, data: d });
    const link = (a: string, c: string, label?: string) => edges.push({
      id: `${a}>${c}`, source: a, target: c, label, labelStyle: { fontSize: 9 },
      markerEnd: { type: MarkerType.ArrowClosed }, style: { stroke: "#8a96a0" },
    });

    // Column 0: data inputs
    const inputs = run.run_data.filter((r) => r.status === "published").slice(0, 5);
    inputs.forEach((r, i) => add(`in${i}`, 0, i * 92, { kind: "input", title: r.fact, body: `${r.value} · ${r.source.slice(0, 60)}`, status: r.status }));
    const ai = inputs.length * 92;
    add("conv", 0, ai, { kind: "input", title: "Intent → purchase rate", body: `${Math.round((run.study.conversion_rate ?? 0.3) * 100)}% assumed; replace with pilot data`, status: "assumption" });
    add("sales", 0, ai + 92, { kind: "input", title: "Actual sales / field data", body: "none loaded", status: "missing" });

    // Column 1: models
    add("pop", 320, 40, { kind: "model", title: `Synthetic population (n=${run.study.n})`, body: `${run.population_check.length} checks vs published targets; seed ${run.study.seed}`, status: "derived" });
    add("beh", 320, 160, { kind: "model", title: "Behavioural model", body: `${run.versions.behavioral_model} · engine ${run.engine}`, status: "derived" });
    add("soc", 320, 280, { kind: "model", title: "Social influence model", body: `${run.versions.social_model}; ${run.study.rounds} word-of-mouth rounds`, status: "derived" });
    inputs.forEach((_, i) => link(`in${i}`, "pop"));
    link("pop", "beh"); link("beh", "soc");

    // Column 2: evidence for the chosen scenario, plus competitors
    const m = s.measures;
    add("intent", 640, 0, { kind: "evidence", title: `Stated intent ${m.stated_intent_pct.value}%`, body: `${v.brief.scenario_name} · 95% CI ${s.interested_ci[0]}–${s.interested_ci[1]}%`, status: "derived" });
    add("stab", 640, 100, { kind: "evidence", title: `Stable across ${s.stability.runs} seeds`, body: `SD ${s.stability.sd} pts, range ${s.stability.min}–${s.stability.max}%`, status: "derived" });
    add("herd", 640, 200, { kind: "evidence", title: s.herding.flag ? "Herding flagged" : "No herding collapse", body: `opinion diversity drop ${s.herding.diversity_drop_pct}%`, status: "derived" });
    add("obj", 640, 300, { kind: "evidence", title: "Top objection", body: s.objections[0] ? `${s.objections[0].label} (${s.objections[0].pct}%)` : "none", status: "derived" });
    add("convm", 640, 400, { kind: "evidence", title: `Modelled conversion ${m.modelled_conversion_pct.value}%`, body: m.modelled_conversion_pct.method, status: "assumption" });
    const others = run.variants.map((x, i) => ({ x, i })).filter(({ i }) => i !== b);
    others.forEach(({ x, i }, k) => add(`alt${i}`, 640, 500 + k * 90, { kind: "evidence", title: `vs ${x.brief.scenario_name}`, body: `stated intent ${x.summary.measures.stated_intent_pct.value}% (CI ${x.summary.interested_ci[0]}–${x.summary.interested_ci[1]}%)`, status: "derived" }));
    ["intent", "stab", "herd", "obj"].forEach((e) => link("soc", e));
    link("conv", "convm"); link("intent", "convm");
    others.forEach(({ i }) => link("soc", `alt${i}`));

    // Column 3: recommendation and confidence
    add("conf", 960, 380, { kind: "evidence", title: `Confidence: ${s.confidence.label}`, body: s.confidence.reasons.join(" "), status: "derived" });
    add("rec", 960, 180, { kind: "decision", title: "Recommendation", body: `Shortlist "${v.brief.scenario_name}" for a real-world test (highest simulated stated intent).` });
    ["intent", "stab", "herd", "convm", ...others.map(({ i }) => `alt${i}`)].forEach((e) => link(e, "rec"));
    link("conf", "rec", "qualifies"); link("sales", "conf", "absent");
    link("obj", "rec", "address");
    return { nodes, edges };
  }, [run, vi]);

  return (
    <div className="h-[640px] rounded-xl border border-line" style={{ background: "#fffdf8" }}>
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView minZoom={0.2} nodesConnectable={false}>
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
