"use client";
import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Persona, Run } from "@ses/api-client";
import { Badge, Card, Loading, PageHeader, Prov, SimLabel, ChartAlt } from "@/components/ui";
import { useMeta, useRun } from "@/lib/run";
import { useLang, useT } from "@/lib/i18n";
import { DIMS, sortValues, type DimKey } from "@/lib/dims";
import { fmtNum } from "@/lib/format";
import { AudienceCompare } from "@/components/AudienceCompare";

export default function PopulationPage() {
  const q = useRun();
  if (!q.data) return <Loading q={q} />;
  return <Pop run={q.data} key={q.data.run_id ?? "demo"} />;
}

function Pop({ run }: { run: Run }) {
  const tr = useT();
  const { lang } = useLang();
  const meta = useMeta();
  // Governorate names come in English from the run; Arabic names come from /api/meta.
  const govName = (name: string) => (lang === "ar" ? meta.data?.governorates.find((g) => g.name === name)?.name_ar ?? name : name);
  const [filters, setFilters] = useState<Partial<Record<DimKey, string>>>({});
  const [sel, setSel] = useState<Persona | null>(run.personas[0]);
  const [search, setSearch] = useState("");
  const people = useMemo(() => run.personas.filter((p) =>
    DIMS.every((d) => !filters[d.key] || d.value(p) === filters[d.key]) &&
    (!search || p.name.includes(search) || p.id.includes(search) || p.occupation.includes(search))), [run, filters, search]);
  const dist = (d: (typeof DIMS)[number]) => {
    const c: Record<string, number> = {};
    people.forEach((p) => (c[d.value(p)] = (c[d.value(p)] ?? 0) + 1));
    return sortValues(Object.keys(c)).map((k) => ({ k: d.label(k, tr, govName), n: c[k] }));
  };
  const nFiltered = people.length;
  return (
    <>
      <PageHeader title="Population Explorer" sub={tr("pop.sub", { n: run.personas.length, place: run.variants[0].brief.city })} right={<SimLabel />} />
      <Card className="mb-4" title={tr("pop.filters")}>
        <div className="flex flex-wrap items-end gap-3">
          {DIMS.map((d) => (
            <label key={d.key} className="text-xs text-muted">{tr(d.title)}
              <select className="mt-1 block rounded-md border border-line bg-panel px-2 py-1 text-sm text-ink" value={filters[d.key] ?? ""}
                onChange={(e) => setFilters((f) => ({ ...f, [d.key]: e.target.value }))}>
                <option value="">{tr("pop.all")}</option>
                {sortValues([...new Set(run.personas.map(d.value))]).map((v) => <option key={v} value={v}>{d.label(v, tr, govName)}</option>)}
              </select>
            </label>
          ))}
          <input className="rounded-md border border-line bg-panel px-2 py-1 text-sm" placeholder={tr("pop.search")} value={search} onChange={(e) => setSearch(e.target.value)} />
          <span className="text-sm">{tr("pop.count", { k: nFiltered, n: run.personas.length })}</span>
          {nFiltered < 10 && nFiltered > 0 && <span className="border-s-2 border-no ps-2 text-xs text-no">{tr("pop.precision")}</span>}
        </div>
        <p className="mt-2 text-[11px] text-muted">{tr("pop.weightsNote")}</p>
      </Card>
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="grid gap-4 md:grid-cols-2 lg:col-span-7">
          {DIMS.map((d) => (
            <Card key={d.key} title={<>{tr(d.title)} <Prov status="derived" source={tr("pop.countSource")} /></>}>
              <ChartAlt caption={tr(d.title)} head={[tr(d.title), tr("pop.agents")]} rows={dist(d).map((x) => [x.k, x.n])} />
              <div dir="ltr" aria-hidden><ResponsiveContainer width="100%" height={140}>
                <BarChart accessibilityLayer={false} data={dist(d)} margin={{ top: 4, right: 4, left: -24, bottom: 0 }}>
                  <CartesianGrid stroke="#f0f0f0" vertical={false} />
                  <XAxis dataKey="k" tick={{ fontSize: 10 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                  <Tooltip formatter={(v) => [tr("bi.nAgents", { n: String(v) }), tr(d.title)]} />
                  <Bar dataKey="n" fill="#6e8fd6" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer></div>
            </Card>
          ))}
          <Card className="md:col-span-2" title={tr("pop.vsTargets")}>
            <div className="overflow-x-auto" tabIndex={0}>
            <table className="w-full text-sm"><tbody>
              {run.population_check.map((c) => (
                <tr key={c.metric} className="border-b border-line last:border-0"><td className="py-1" dir="auto">{c.metric}</td><td className="text-end tabular-nums">{c.sample}</td><td className="text-end tabular-nums text-muted">{tr("pop.target", { t: c.target })}</td><td className="ps-3 text-xs text-muted">{c.source}</td></tr>
              ))}
            </tbody></table>
            </div>
          </Card>
        </div>
        <div className="space-y-4 lg:col-span-5">
          <Card title={tr("pop.agents")}>
            <div className="max-h-72 overflow-y-auto" tabIndex={0} role="region" aria-label={tr("pop.agentsList")}>
              <div className="overflow-x-auto" tabIndex={0}>
              <table className="w-full text-sm"><tbody>
                {people.map((p) => (
                  <tr key={p.id} onClick={() => setSel(p)} className={`cursor-pointer border-b border-line hover:bg-bg ${sel?.id === p.id ? "bg-bg" : ""}`}>
                    <td className="py-1 text-xs text-muted">{p.id}</td><td className="ar">{p.name}</td><td className="text-xs">{fmtNum(p.age, lang)} · {tr(p.urban ? "dims.urban" : "dims.rural")} · {tr("dims.q", { q: p.quintile })}</td>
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
                    <Badge tone="violet">{tr("pop.simPersona")}</Badge>
                  </div>
                  <p className="ar mt-0.5 text-[13px] text-muted" dir="rtl">{sel.place} · {sel.occupation}</p>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {[tr("pop.yrs", { a: sel.age }), DIMS[2].label(sel.gender, tr), tr(sel.urban ? "dims.urban" : "dims.rural"), tr("pop.spendingQ", { q: sel.quintile }), tr("pop.household", { n: sel.hh_size }), sel.internet ? (sel.online_daily ? tr("pop.onlineDaily") : tr("dims.usesInternet")) : tr("dims.noInternet")].map((x) => (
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
              <p className="border-t border-line px-5 py-3 text-[11.5px] text-faint">{tr("pop.personaNote")}</p>
            </section>
          )}
          <Card title={tr("pop.sources")}>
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
