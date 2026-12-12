"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { GitCompare, Save, Trash2 } from "lucide-react";
import { Btn, Card } from "@/components/ui";
import { api } from "@/lib/api";
import { queryClient } from "@/lib/run";
import { useLang, useT } from "@/lib/i18n";
import type { MessageKey } from "@/lib/messages";

// Compare two audiences and keep reusable ones (M4-04 on the M2-08 population API). Both samples use the same
// seed and method, so a difference comes from the definition, not from sampling noise (blueprint 10.3).
type Aud = { governorate: string; area: string; income_quintiles: number[] };
const AREAS = [["mix", "studio.area.mix"], ["urban", "studio.area.urban"], ["rural", "studio.area.rural"]] as const satisfies readonly (readonly [string, MessageKey])[];
const sel = "h-8 rounded-md border border-line bg-panel px-2 text-[12.5px] shadow-card";
const pct = (x: number) => `${Math.round(100 * x)}%`;

async function popCall<T>(path: string, body?: unknown, method = "POST"): Promise<T> {
  const r = await fetch(`/api/v1/population${path}`, body === undefined && method === "GET" ? {} : {
    method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? r.statusText);
  return r.json();
}

type Filters = { governorates: { key: string; name: string; name_ar?: string }[] };
type Saved = { id: number; name: string; definition: Aud & Record<string, unknown> };
type Warning = { level: string; code: string; message: string };
type Compare = {
  composition_differences: { metric: string; a: number; b: number; difference: number }[];
  distribution_differences: Record<string, { label: string; a_share: number; b_share: number; difference: number }[]>;
  note: string;
  a: { warnings: Warning[] }; b: { warnings: Warning[] };
};

function AudienceForm({ label, value, onChange, govs }: { label: string; value: Aud; onChange: (a: Aud) => void; govs: Filters["governorates"] }) {
  const tr = useT();
  const { lang } = useLang();
  return (
    <div className="space-y-2 rounded-lg border border-line p-3">
      <div className="text-[13px] font-semibold">{label}</div>
      <div className="flex flex-wrap gap-2">
        <select aria-label={`${label}: ${tr("dims.gov")}`} className={sel} value={value.governorate} onChange={(e) => onChange({ ...value, governorate: e.target.value })}>
          {govs.map((g) => <option key={g.key} value={g.key}>{lang === "ar" && g.name_ar ? g.name_ar : g.name}</option>)}
        </select>
        <select aria-label={`${label}: ${tr("dims.area")}`} className={sel} value={value.area} onChange={(e) => onChange({ ...value, area: e.target.value })}>
          {AREAS.map(([k, l]) => <option key={k} value={k}>{tr(l)}</option>)}
        </select>
      </div>
      <div className="flex flex-wrap gap-2 text-[12px]">
        {[1, 2, 3, 4, 5].map((q) => (
          <label key={q} className="flex items-center gap-1"><input type="checkbox" checked={value.income_quintiles.includes(q)}
            onChange={(e) => onChange({ ...value, income_quintiles: e.target.checked ? [...value.income_quintiles, q] : value.income_quintiles.filter((x) => x !== q) })} />{tr("dims.q", { q })}</label>))}
        <span className="text-faint">{tr("aud.quintilesHint")}</span>
      </div>
    </div>
  );
}

export function AudienceCompare() {
  const tr = useT();
  const filters = useQuery({ queryKey: ["pop-filters"], queryFn: () => popCall<Filters>("/filters", undefined, "GET"), enabled: !api.isOffline });
  const saved = useQuery({ queryKey: ["pop-saved"], queryFn: () => popCall<Saved[]>("/audiences", undefined, "GET"), enabled: !api.isOffline });
  const [a, setA] = useState<Aud>({ governorate: "cairo", area: "urban", income_quintiles: [] });
  const [b, setB] = useState<Aud>({ governorate: "sohag", area: "rural", income_quintiles: [] });
  const [name, setName] = useState("");
  const cmp = useMutation<Compare>({ mutationFn: () => popCall<Compare>("/audience/compare", { a, b, n: 200 }) });
  const save = useMutation({ mutationFn: () => popCall("/audiences", { name, audience: a }),
    onSuccess: () => { setName(""); queryClient.invalidateQueries({ queryKey: ["pop-saved"] }); } });
  const del = useMutation({ mutationFn: (id: number) => popCall(`/audiences/${id}`, undefined, "DELETE"),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["pop-saved"] }) });
  if (api.isOffline) return <Card className="mt-4" title={tr("aud.titleOffline")}><p className="text-sm text-muted">{tr("aud.offline")}</p></Card>;
  const govs = filters.data?.governorates ?? [];
  const r = cmp.data;
  return (
    <div className="mt-4 grid gap-4 lg:grid-cols-12">
      <Card className="lg:col-span-8" title={<span className="flex items-center gap-2"><GitCompare size={16} />{tr("aud.compareTitle")}</span>}
        sub={tr("aud.compareSub")}>
        <div className="grid gap-3 md:grid-cols-2">
          <AudienceForm label={tr("aud.a")} value={a} onChange={setA} govs={govs} />
          <AudienceForm label={tr("aud.b")} value={b} onChange={setB} govs={govs} />
        </div>
        <Btn className="mt-3" disabled={cmp.isPending || !govs.length} onClick={() => cmp.mutate()}>{cmp.isPending ? tr("aud.building") : tr("aud.compare")}</Btn>
        {cmp.error && <p className="mt-2 text-sm text-no">{String((cmp.error as Error).message)}</p>}
        {r && (
          <div className="mt-4 space-y-4">
            <div className="overflow-x-auto" tabIndex={0}>
            <table className="w-full text-sm">
              <thead><tr className="text-xs text-muted"><th className="text-start">{tr("aud.measure")}</th><th className="text-end">A</th><th className="text-end">B</th><th className="text-end">B − A</th></tr></thead>
              <tbody>{r.composition_differences.map((d) => (
                <tr key={d.metric} className="border-t border-line"><td className="py-1" dir="auto">{d.metric.replaceAll("_", " ")}</td>
                  <td className="num text-end">{d.a}</td><td className="num text-end">{d.b}</td><td className="num text-end">{d.difference > 0 ? "+" : ""}{d.difference}</td></tr>))}
              </tbody>
            </table>
            </div>
            <div className="grid gap-3 md:grid-cols-2">
              {Object.entries(r.distribution_differences).filter(([k]) => !["Governorate", "Area", "HIECS stratum"].includes(k)).map(([k, rows]) => (
                <div key={k}><div className="text-xs font-semibold text-muted" dir="auto">{k}</div>
                  {rows.map((x) => <div key={x.label} className="flex justify-between text-[12.5px]"><span dir="auto">{x.label}</span><span className="num">{tr("aud.vs", { a: pct(x.a_share), b: pct(x.b_share) })}</span></div>)}
                </div>))}
            </div>
            {[...r.a.warnings, ...r.b.warnings].length > 0 && (
              <ul className="list-disc ps-4 text-[12px] text-muted">{[...new Set([...r.a.warnings, ...r.b.warnings].map((w) => w.message))].map((m) => <li key={m} dir="auto">{m}</li>)}</ul>)}
            <p className="text-[12px] text-muted" dir="auto">{r.note}</p>
          </div>
        )}
      </Card>
      <Card className="lg:col-span-4" title={<span className="flex items-center gap-2"><Save size={16} />{tr("aud.saved")}</span>} sub={tr("aud.savedSub")}>
        <div className="flex gap-2">
          <input className={`${sel} min-w-0 flex-1`} placeholder={tr("aud.namePlaceholder")} value={name} onChange={(e) => setName(e.target.value)} />
          <Btn disabled={!name || save.isPending} onClick={() => save.mutate()}>{tr("aud.saveA")}</Btn>
        </div>
        {save.error && <p className="mt-2 text-sm text-no">{String((save.error as Error).message)}</p>}
        <ul className="mt-3 space-y-1 text-sm">
          {(saved.data ?? []).map((s) => (
            <li key={s.id} className="flex items-center justify-between gap-2 border-b border-line py-1.5 last:border-0">
              <button className="text-start text-brand underline" title={tr("aud.load")}
                onClick={() => setA({ governorate: s.definition.governorate, area: s.definition.area, income_quintiles: s.definition.income_quintiles ?? [] })}>{s.name}</button>
              <span className="text-[11px] text-muted">{s.definition.governorate} · {s.definition.area}</span>
              <button aria-label={tr("aud.delete", { name: s.name })} onClick={() => del.mutate(s.id)}><Trash2 size={13} className="text-faint" /></button>
            </li>))}
          {saved.data?.length === 0 && <li className="text-[12.5px] text-muted">{tr("aud.none")}</li>}
        </ul>
      </Card>
    </div>
  );
}
