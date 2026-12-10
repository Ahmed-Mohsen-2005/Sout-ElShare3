"use client";
import { Card, Loading, PageHeader } from "@/components/ui";
import { useMeta } from "@/lib/run";
import { api } from "@/lib/api";

export default function Settings() {
  const q = useMeta();
  if (!q.data) return <Loading q={q} />;
  const m = q.data;
  return (
    <>
      <PageHeader title="Workspace Settings" sub="Read-only for now (task M4-15)." />
      <div className="grid gap-4 md:grid-cols-2">
        <Card title="Models and engine">
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-muted">LLM available</dt><dd>{m.llm_available ? "yes" : "no (rules engine only)"}</dd>
            <dt className="text-muted">Consumer agent model</dt><dd>{m.model}</dd>
            <dt className="text-muted">Max agents per run</dt><dd>{m.max_agents}</dd>
            <dt className="text-muted">Herding model</dt><dd>λ={m.herding.lambda}, max step {m.herding.max_step}</dd>
            <dt className="text-muted">API</dt><dd>{api.isOffline ? "offline (cached fixture)" : "connected"}</dd>
          </dl>
        </Card>
        <Card title="Price inflators (CPI, survey year to today)">
          <ul className="grid grid-cols-2 gap-1 text-sm">
            {Object.entries(m.inflators).map(([k, v]) => <li key={k}><span className="text-muted">{k}</span> ×{v}</li>)}
          </ul>
        </Card>
      </div>
    </>
  );
}
