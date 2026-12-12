"use client";
import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Persona, Run } from "@ses/api-client";
import { Badge, Card, Loading, PageHeader, Prov, SimLabel } from "@/components/ui";
import { useRun } from "@/lib/run";
import { AudienceCompare } from "@/components/AudienceCompare";

export default function PopulationPage() {
  const q = useRun();
  if (!q.data) return <Loading q={q} />;
  return <Pop run={q.data} key={q.data.run_id ?? "demo"} />;
}

const DIMS: { key: string; label: string; of: (p: Persona) => string }[] = [
  { key: "gov", label: "Governorate", of: (p) => p.gov_name },
  { key: "area", label: "Area", of: (p) => (p.urban ? "Urban" : "Rural") },
  { key: "gender", label: "Gender", of: (p) => p.gender },
  { key: "age", label: "Age", of: (p) => (p.age < 30 ? "18–29" : p.age < 45 ? "30–44" : p.age < 60 ? "45–59" : "60+") },
  { key: "quintile", label: "Spending quintile", of: (p) => `Q${p.quintile}` },
  { key: "internet", label: "Internet", of: (p) => (p.internet ? "Uses internet" : "No internet") },
  { key: "hh", label: "Household size", of: (p) => (p.hh_size >= 7 ? "7+" : String(p.hh_size)) },
];

function Pop({ run }: { run: Run }) {
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [sel, setSel] = useState<Persona | null>(run.personas[0]);
  const [search, setSearch] = useState("");
  const people = useMemo(() => run.personas.filter((p) =>
    DIMS.every((d) => !filters[d.key] || d.of(p) === filters[d.key]) &&
    (!search || p.name.includes(search) || p.id.includes(search) || p.occupation.includes(search))), [run, filters, search]);
  const dist = (d: (typeof DIMS)[number]) => {
    const c: Record<string, number> = {};
    people.forEach((p) => (c[d.of(p)] = (c[d.of(p)] ?? 0) + 1));
    return Object.entries(c).sort((a, b) => a[0].localeCompare(b[0], "en", { numeric: true })).map(([k, n]) => ({ k, n }));
  };
  const nFiltered = people.length;
  return (
    <>
      <PageHeader title="Population Explorer" sub={`${run.personas.length} synthetic households for ${run.variants[0].brief.city}, sampled from published HIECS 2021/22 and Census 2017 tables.`} right={<SimLabel />} />
      <Card className="mb-4" title="Segment filters">
        <div className="flex flex-wrap items-end gap-3">
          {DIMS.map((d) => (
            <label key={d.key} className="text-xs text-muted">{d.label}
              <select className="mt-1 block rounded-md border border-line bg-panel px-2 py-1 text-sm text-ink" value={filters[d.key] ?? ""}
                onChange={(e) => setFilters((f) => ({ ...f, [d.key]: e.target.value }))}>
                <option value="">all</option>
                {[...new Set(run.personas.map(d.of))].sort().map((v) => <option key={v}>{v}</option>)}
              </select>
            </label>
          ))}
          <input className="rounded-md border border-line bg-panel px-2 py-1 text-sm" placeholder="search name, id, job" value={search} onChange={(e) => setSearch(e.target.value)} />
          <span className="text-sm">{nFiltered} of {run.personas.length} agents</span>
          {nFiltered < 10 && nFiltered > 0 && <span className="border-s-2 border-no ps-2 text-xs text-no">Precision warning: under 10 agents, do not read results for this segment.</span>}
        </div>
        <p className="mt-2 text-[11px] text-muted">Counts are unweighted agent counts. Agents are drawn in proportion to Census 2017 population and urban share, so no extra weights are applied here. No survey weights are available yet (calibrated-aggregate fallback until licensed microdata), so weighted and unweighted counts are equal. HIECS publishes six regional strata, not 27 governorates: governorate rows inherit their region&apos;s spending.</p>
      </Card>
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="grid gap-4 md:grid-cols-2 lg:col-span-7">
          {DIMS.map((d) => (
            <Card key={d.key} title={<>{d.label} <Prov status="derived" source="count of sampled synthetic agents" /></>}>
              <ResponsiveContainer width="100%" height={140}>
                <BarChart data={dist(d)} margin={{ top: 4, right: 4, left: -24, bottom: 0 }}>
                  <CartesianGrid stroke="#f0f0f0" vertical={false} />
                  <XAxis dataKey="k" tick={{ fontSize: 10 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                  <Tooltip formatter={(v) => [`${v} agents`, d.label]} />
                  <Bar dataKey="n" fill="#6e8fd6" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </Card>
          ))}
          <Card className="md:col-span-2" title="Sample vs published targets">
            <div className="overflow-x-auto">
            <table className="w-full text-sm"><tbody>
              {run.population_check.map((c) => (
                <tr key={c.metric} className="border-b border-line last:border-0"><td className="py-1">{c.metric}</td><td className="text-end tabular-nums">{c.sample}</td><td className="text-end tabular-nums text-muted">target {c.target}</td><td className="ps-3 text-xs text-muted">{c.source}</td></tr>
              ))}
            </tbody></table>
            </div>
          </Card>
        </div>
        <div className="space-y-4 lg:col-span-5">
          <Card title="Agents">
            <div className="max-h-72 overflow-y-auto">
              <div className="overflow-x-auto">
              <table className="w-full text-sm"><tbody>
                {people.map((p) => (
                  <tr key={p.id} onClick={() => setSel(p)} className={`cursor-pointer border-b border-line hover:bg-bg ${sel?.id === p.id ? "bg-bg" : ""}`}>
                    <td className="py-1 text-xs text-muted">{p.id}</td><td className="ar">{p.name}</td><td className="text-xs">{p.age} · {p.urban ? "urban" : "rural"} · Q{p.quintile}</td>
                  </tr>))}
              </tbody></table>
              </div>
            </div>
          </Card>
          {sel && (
            <section className="overflow-hidden rounded-xl border border-line bg-panel shadow-card">
              <div className="flex items-start gap-4 border-b border-line bg-gradient-to-b from-subtle to-panel p-5">
                <span aria-hidden className="ar grid h-14 w-14 shrink-0 place-items-center rounded-full border border-line bg-panel text-[22px] font-semibold text-muted shadow-card">{sel.name.slice(0, 1)}</span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="ar text-[18px] font-semibold">{sel.name}</h2>
                    <Badge tone="violet">Simulated persona</Badge>
                  </div>
                  <p className="ar mt-0.5 text-[13px] text-muted" dir="rtl">{sel.place} · {sel.occupation}</p>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {[`${sel.age} yrs`, sel.gender, sel.urban ? "urban" : "rural", `spending Q${sel.quintile}`, `household of ${sel.hh_size}`, sel.internet ? (sel.online_daily ? "online daily" : "uses internet") : "no internet"].map((x) => (
                      <span key={x} className="rounded-md bg-subtle px-2 py-0.5 text-[12px] text-muted ring-1 ring-inset ring-line">{x}</span>
                    ))}
                  </div>
                </div>
                <span className="mono shrink-0 text-[11.5px] text-faint">{sel.id}</span>
              </div>
              <dl className="grid grid-cols-2 gap-px bg-line">
                {sel.facts.map((f) => (
                  <div key={f.key} className="bg-panel px-4 py-3" title={f.source}>
                    <dt className="ar flex items-center justify-between gap-2 text-[12px] text-faint">{f.label}<Prov status={f.status} source={f.source} compact /></dt>
                    <dd className="ar mt-0.5 text-[13.5px]">{f.value}</dd>
                  </div>
                ))}
              </dl>
              <p className="border-t border-line px-5 py-3 text-[11.5px] text-faint">Built from published survey aggregates with a synthetic name. Not a real person and not an interview.</p>
            </section>
          )}
          <Card title="Data sources and vintage">
            <ul className="space-y-1 text-xs">
              {[...new Set(run.run_data.map((r) => r.source))].map((s) => <li key={s}>{s}</li>)}
            </ul>
          </Card>
        </div>
      </div>
      <AudienceCompare />
    </>
  );
}
