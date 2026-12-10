"use client";
import clsx from "clsx";
import type { Decision, Provenance } from "@ses/api-client";
import { NAV, useLang } from "@/lib/i18n";

export const DEC_COLOR: Record<Decision, string> = { interested: "#198038", maybe: "#b28600", no: "#da1e28" };
export const DEC_AR: Record<Decision, string> = { interested: "مهتم", maybe: "ممكن", no: "لأ" };

// Provenance marker: one small square whose fill says where a number comes from.
const PROV: Record<Provenance, { label: string; mark: string; tip: string }> = {
  published: { label: "published", mark: "bg-ink border-ink", tip: "From a published dataset" },
  derived: { label: "derived", mark: "border-ink bg-[linear-gradient(135deg,var(--ink)_50%,transparent_50%)]", tip: "Computed by the model from data" },
  assumption: { label: "assumption", mark: "border-dashed border-accent bg-transparent", tip: "Our assumption; replace with real data" },
  missing: { label: "missing", mark: "border-no bg-transparent", tip: "No data loaded" },
};

export function Prov({ status, source, compact }: { status: Provenance; source?: string; compact?: boolean }) {
  const p = PROV[status] ?? PROV.missing;
  return (
    <span title={source ? `${p.tip}. Source: ${source}` : p.tip}
      className={clsx("inline-flex shrink-0 items-center gap-1 text-[11px] font-normal",
        status === "missing" ? "text-no" : status === "assumption" ? "text-accent" : "text-muted")}>
      <i aria-hidden className={clsx("inline-block h-2 w-2 border", p.mark)} />
      {!compact && p.label}
    </span>
  );
}

export function ProvLegend() {
  return (
    <div className="flex flex-wrap gap-3">
      {(Object.keys(PROV) as Provenance[]).map((k) => <Prov key={k} status={k} />)}
    </div>
  );
}

export function Card({ title, right, children, className }: { title?: React.ReactNode; right?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <section className={clsx("rounded-md border border-line bg-panel p-4", className)}>
      {(title || right) && (
        <header className="mb-3 flex items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 text-[13px] font-semibold text-ink">{title}</h2>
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
    <div className="rounded-md border border-line bg-panel px-4 py-3" title={method}>
      <div className="flex items-center justify-between gap-2 text-xs text-muted">
        <span>{label}</span>
        <Prov status={status} source={method} />
      </div>
      <div className="num mt-1.5 text-[26px] font-medium leading-none">
        {value ?? "—"}{value !== null && value !== undefined && unit ? <span className="ms-0.5 text-sm text-muted">{unit}</span> : null}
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
        <h1 className="text-[22px] font-semibold">{ar ? <span className="ar">{ar}</span> : title}{ar && <span className="ms-2 text-sm font-normal text-muted">{title}</span>}</h1>
        {sub && <p className="mt-1 max-w-3xl text-sm text-muted">{sub}</p>}
      </div>
      {right}
    </div>
  );
}

export function SimLabel({ className }: { className?: string }) {
  return (
    <span className={clsx("inline-flex items-center gap-1.5 border-s-2 border-sim ps-2 text-xs text-sim", className)}>
      Simulated: synthetic households, not real respondents
    </span>
  );
}

export function Btn({ className, variant = "primary", ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" }) {
  return (
    <button {...p} className={clsx(
      "inline-flex h-8 items-center gap-1.5 rounded-md px-3 text-[13px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-40",
      variant === "primary" ? "bg-brand text-white hover:bg-[#002d9c]" : "border border-line-strong bg-panel text-ink hover:bg-bg",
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
    <div className="flex h-2 w-full overflow-hidden rounded-sm bg-line">
      {(["interested", "maybe", "no"] as Decision[]).map((d) => (
        <div key={d} style={{ width: `${counts[d]}%`, background: DEC_COLOR[d] }} title={`${d} ${counts[d]}%`} />
      ))}
    </div>
  );
}
