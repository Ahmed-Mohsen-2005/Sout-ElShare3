"use client";
import clsx from "clsx";
import type { Decision, Provenance } from "@ses/api-client";
import { NAV, useLang } from "@/lib/i18n";

export const DEC_COLOR: Record<Decision, string> = { interested: "#1f8a5b", maybe: "#d39b1a", no: "#c0392b" };
export const DEC_AR: Record<Decision, string> = { interested: "مهتم", maybe: "ممكن", no: "لأ" };

const PROV: Record<Provenance, { label: string; cls: string; tip: string }> = {
  published: { label: "published", cls: "bg-emerald-50 text-emerald-800 border-emerald-200", tip: "From a published dataset" },
  derived: { label: "derived", cls: "bg-sky-50 text-sky-800 border-sky-200", tip: "Computed by the model from data" },
  assumption: { label: "assumption", cls: "bg-amber-50 text-amber-800 border-amber-200", tip: "Our assumption; replace with real data" },
  missing: { label: "missing", cls: "bg-rose-50 text-rose-800 border-rose-200", tip: "No data loaded" },
};

export function Prov({ status, source }: { status: Provenance; source?: string }) {
  const p = PROV[status] ?? PROV.missing;
  return (
    <span title={source ? `${p.tip}. Source: ${source}` : p.tip}
      className={clsx("inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide", p.cls)}>
      {p.label}
    </span>
  );
}

export function Card({ title, right, children, className }: { title?: React.ReactNode; right?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <section className={clsx("rounded-xl border border-line bg-panel p-4 shadow-sm", className)}>
      {(title || right) && (
        <header className="mb-3 flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-ink">{title}</h2>
          {right}
        </header>
      )}
      {children}
    </section>
  );
}

export function Stat({ label, value, unit, status, method, hint }: {
  label: string; value: React.ReactNode; unit?: string; status: Provenance; method?: string; hint?: string;
}) {
  return (
    <div className="rounded-xl border border-line bg-panel p-4 shadow-sm" title={method}>
      <div className="flex items-center justify-between gap-2 text-xs text-muted">
        <span>{label}</span>
        <Prov status={status} source={method} />
      </div>
      <div className="mt-1 text-2xl font-semibold tabular-nums">
        {value ?? "—"}{value !== null && value !== undefined && unit ? <span className="ms-0.5 text-base text-muted">{unit}</span> : null}
      </div>
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
    </div>
  );
}

export function PageHeader({ title, sub, right }: { title: string; sub?: React.ReactNode; right?: React.ReactNode }) {
  const { lang } = useLang();
  const ar = lang === "ar" ? (title === "Live Simulation Control Room" ? "غرفة التحكم في المحاكاة" : NAV.find((n) => title.startsWith(n.en))?.ar) : undefined;
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{ar ? <span className="ar">{ar}</span> : title}{ar && <span className="ms-2 text-sm font-normal text-muted">{title}</span>}</h1>
        {sub && <p className="mt-1 max-w-3xl text-sm text-muted">{sub}</p>}
      </div>
      {right}
    </div>
  );
}

export function SimLabel({ className }: { className?: string }) {
  return (
    <span className={clsx("inline-flex items-center gap-1 rounded-full bg-violet-100 px-2 py-0.5 text-[11px] font-semibold text-violet-800", className)}>
      ● SIMULATED: synthetic agents, not real people
    </span>
  );
}

export function Btn({ className, variant = "primary", ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" }) {
  return (
    <button {...p} className={clsx(
      "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition disabled:opacity-40",
      variant === "primary" ? "bg-brand text-white hover:bg-brand/90" : "border border-line bg-panel hover:bg-bg",
      className)} />
  );
}

export function Loading({ q }: { q: { isLoading: boolean; error: unknown } }) {
  if (q.isLoading) return <div className="p-8 text-sm text-muted">Loading run…</div>;
  if (q.error) return <div className="p-8 text-sm text-no">Could not load: {String(q.error)}</div>;
  return null;
}

export function DecisionBar({ counts }: { counts: Record<Decision, number> }) {
  return (
    <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-line">
      {(["interested", "maybe", "no"] as Decision[]).map((d) => (
        <div key={d} style={{ width: `${counts[d]}%`, background: DEC_COLOR[d] }} title={`${d} ${counts[d]}%`} />
      ))}
    </div>
  );
}
