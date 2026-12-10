"use client";
import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Persona, Run } from "@ses/api-client";
import { Card, Loading, PageHeader, Prov, SimLabel } from "@/components/ui";
import { useRun } from "@/lib/run";

export default function PopulationPage() {
  const q = useRun();
  if (!q.data) return <Loading q={q} />;
  return <Pop run={q.data} key={q.data.run_id ?? "demo"} />;
}

const DIMS: { key: string; label: string; of: (p: Persona) => string }[] = [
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
          {nFiltered < 10 && nFiltered > 0 && <span className="rounded bg-rose-50 px-2 py-0.5 text-xs text-no">Precision warning: under 10 agents, do not read results for this segment.</span>}
        </div>
        <p className="mt-2 text-[11px] text-muted">Counts are unweighted agent counts. Agents are drawn in proportion to Census 2017 population and urban share, so no extra weights are applied here; weighted segment totals come with M2-08.</p>
      </Card>
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="grid gap-4 md:grid-cols-2 lg:col-span-7">
          {DIMS.map((d) => (
            <Card key={d.key} title={<>{d.label} <Prov status="derived" source="count of sampled synthetic agents" /></>}>
              <ResponsiveContainer width="100%" height={140}>
                <BarChart data={dist(d)} margin={{ top: 4, right: 4, left: -24, bottom: 0 }}>
                  <CartesianGrid stroke="#eee9de" vertical={false} />
                  <XAxis dataKey="k" tick={{ fontSize: 10 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                  <Tooltip formatter={(v) => [`${v} agents`, d.label]} />
                  <Bar dataKey="n" fill="#0f4c5c" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </Card>
          ))}
          <Card className="md:col-span-2" title="Sample vs published targets">
            <table className="w-full text-sm"><tbody>
              {run.population_check.map((c) => (
                <tr key={c.metric} className="border-b border-line last:border-0"><td className="py-1">{c.metric}</td><td className="text-end tabular-nums">{c.sample}</td><td className="text-end tabular-nums text-muted">target {c.target}</td><td className="ps-3 text-xs text-muted">{c.source}</td></tr>
              ))}
            </tbody></table>
          </Card>
        </div>
        <div className="space-y-4 lg:col-span-5">
          <Card title="Agents">
            <div className="max-h-72 overflow-y-auto">
              <table className="w-full text-sm"><tbody>
                {people.map((p) => (
                  <tr key={p.id} onClick={() => setSel(p)} className={`cursor-pointer border-b border-line hover:bg-bg ${sel?.id === p.id ? "bg-bg" : ""}`}>
                    <td className="py-1 text-xs text-muted">{p.id}</td><td className="ar">{p.name}</td><td className="text-xs">{p.age} · {p.urban ? "urban" : "rural"} · Q{p.quintile}</td>
                  </tr>))}
              </tbody></table>
            </div>
          </Card>
          {sel && (
            <Card title={<span className="ar">{sel.name} <span className="text-xs font-normal text-muted">({sel.id}, synthetic persona)</span></span>}>
              <p className="ar text-sm" dir="rtl">{sel.place} · {sel.occupation} · أسرة {sel.hh_size} أفراد</p>
              <table className="mt-2 w-full text-sm"><tbody>
                {sel.facts.map((f) => (
                  <tr key={f.key} className="border-b border-line align-top last:border-0" title={f.source}>
                    <td className="ar py-1 pe-2 text-xs text-muted">{f.label}</td>
                    <td className="ar pe-2">{f.value}</td>
                    <td><Prov status={f.status} source={f.source} /></td>
                  </tr>))}
              </tbody></table>
            </Card>
          )}
          <Card title="Data sources and vintage">
            <ul className="space-y-1 text-xs">
              {[...new Set(run.run_data.map((r) => r.source))].map((s) => <li key={s}>{s}</li>)}
            </ul>
          </Card>
        </div>
      </div>
    </>
  );
}
