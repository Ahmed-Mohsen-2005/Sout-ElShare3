"use client";
import clsx from "clsx";
import type { Decision, Provenance } from "@ses/api-client";
import { NAV, useLang, useT, type MessageKey } from "@/lib/i18n";
import { decKey } from "@/lib/messages";

// Bar colours: green for interested, neutral grey for maybe, red for no (Radix green9 / gray / red9).
export const DEC_COLOR: Record<Decision, string> = { interested: "#30a46c", maybe: "#c8c8c8", no: "#e5484d" };
// Text colours for the same decisions, dark enough for AA contrast on white.
export const DEC_TEXT: Record<Decision, string> = { interested: "#18794e", maybe: "#5f5f5f", no: "#ce2c31" };
export const DEC_AR: Record<Decision, string> = { interested: "مهتم", maybe: "ممكن", no: "لأ" };

// Provenance marker: one small square whose fill says where a number comes from.
const PROV: Record<Provenance, { mark: string; text: string }> = {
  published: { mark: "bg-ink border-ink", text: "text-muted" },
  derived: { mark: "border-ink bg-[linear-gradient(135deg,var(--ink)_50%,transparent_50%)]", text: "text-muted" },
  assumption: { mark: "border-dashed border-accent bg-transparent", text: "text-accent" },
  missing: { mark: "border-no bg-transparent", text: "text-no" },
};

export function Prov({ status, source, compact }: { status: Provenance; source?: string; compact?: boolean }) {
  const tr = useT();
  const key = (PROV[status] ? status : "missing") as Provenance;
  const p = PROV[key];
  const tip = tr(`prov.${key}Tip` as MessageKey);
  const label = tr(`prov.${key}` as MessageKey);
  return (
    <span title={source ? tr("prov.withSource", { tip, source }) : tip}
      className={clsx("relative inline-flex shrink-0 items-center gap-1.5 text-[11px] font-medium", p.text)}>
      <i aria-hidden className={clsx("inline-block h-[7px] w-[7px] rounded-[1px] border", p.mark)} />
      {compact ? <span className="sr-only">{label}</span> : label}
    </span>
  );
}

export function ProvLegend() {
  return (
    <div className="flex flex-wrap gap-4">
      {(Object.keys(PROV) as Provenance[]).map((k) => <Prov key={k} status={k} />)}
    </div>
  );
}

export function Badge({ children, tone = "gray", className }: { children: React.ReactNode; tone?: "gray" | "green" | "red" | "amber" | "blue" | "violet"; className?: string }) {
  const tones = {
    gray: "bg-subtle text-muted ring-line",
    green: "bg-[#e9f6ef] text-yes ring-[#cdeadb]",
    red: "bg-[#fdecec] text-no ring-[#f8d3d4]",
    amber: "bg-[#fff4e5] text-accent ring-[#fde2bf]",
    blue: "bg-brand-soft text-brand ring-[#d2e3fa]",
    violet: "bg-sim-soft text-sim ring-[#e2dbfa]",
  };
  return <span className={clsx("inline-flex max-w-full items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset", tones[tone], className)}>{children}</span>;
}

export function Card({ title, sub, right, children, className, flush }: {
  title?: React.ReactNode; sub?: React.ReactNode; right?: React.ReactNode; children: React.ReactNode; className?: string; flush?: boolean;
}) {
  return (
    <section className={clsx("min-w-0 rounded-lg border border-line bg-panel shadow-card", className)}>
      {(title || right) && (
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-3.5">
          <div className="min-w-0">
            <h2 className="flex items-center gap-2 text-[14px] font-semibold text-ink">{title}</h2>
            {sub && <p className="mt-0.5 text-[12.5px] text-muted">{sub}</p>}
          </div>
          {right && <div className="max-w-full shrink-0">{right}</div>}
        </header>
      )}
      <div className={flush ? "" : "p-5"}>{children}</div>
    </section>
  );
}

const TINT = { none: "bg-panel", blue: "bg-[#eef4fd]", violet: "bg-[#f3f1fb]", green: "bg-[#edf7f1]", gray: "bg-[#f4f4f5]" } as const;

// Small line of the per-round values, drawn in the tile's ink (ByeWind-style KPI tile: big number plus mini chart).
export function Spark({ values, color = "#171717", height = 28 }: { values: number[]; color?: string; height?: number }) {
  if (values.length < 2) return null;
  const w = 96, max = Math.max(...values, 1), min = Math.min(...values, 0);
  const pts = values.map((v, i) => [(i / (values.length - 1)) * w, height - 3 - ((v - min) / (max - min || 1)) * (height - 6)]);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  return (
    <svg width={w} height={height} viewBox={`0 0 ${w} ${height}`} aria-hidden className="overflow-visible">
      <path d={`${d} L${w},${height} L0,${height} Z`} fill={color} opacity={0.06} />
      <path d={d} fill="none" stroke={color} strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round" />
      <circle cx={pts[pts.length - 1][0]} cy={pts[pts.length - 1][1]} r={2.5} fill={color} />
    </svg>
  );
}

export function Stat({ label, value, unit, status, method, hint, tint = "none", spark, sparkLabel }: {
  label: string; value: React.ReactNode; unit?: string; status: Provenance; method?: string; hint?: string;
  tint?: keyof typeof TINT; spark?: number[]; sparkLabel?: string;
}) {
  return (
    <div className={clsx("min-w-0 rounded-xl px-5 py-4", tint === "none" ? "border border-line shadow-card" : "", TINT[tint])} title={method}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-[13px] font-medium text-ink/80">{label}</span>
        <Prov status={status} source={method} />
      </div>
      <div className="mt-3 flex items-end justify-between gap-3">
        <div className="num text-[30px] font-semibold leading-none tracking-[-0.03em]">
          {value ?? <span className="text-faint">—</span>}
          {value !== null && value !== undefined && unit ? <span className="ms-0.5 text-[17px] font-medium text-faint">{unit}</span> : null}
        </div>
        {spark ? <div className="flex flex-col items-end" title={sparkLabel}><Spark values={spark} />{sparkLabel && <span className="mt-0.5 text-[10.5px] text-faint">{sparkLabel}</span>}</div>
          : sparkLabel && <span className="max-w-[9rem] text-end text-[10.5px] leading-tight text-faint">{sparkLabel}</span>}
      </div>
      {hint && <div className="mt-2.5 truncate text-[12.5px] text-muted">{hint}</div>}
    </div>
  );
}

export function PageHeader({ title, sub, right }: { title: string; sub?: React.ReactNode; right?: React.ReactNode }) {
  const { lang } = useLang();
  const tr = useT();
  // Page titles stay English in code; Arabic comes from the nav labels, or the catalog for titles that are not nav items.
  const ar = lang === "ar" ? (title === "Live Simulation Control Room" ? tr("pageTitle.controlRoom") : NAV.find((n) => title.startsWith(n.en))?.ar) : undefined;
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div className="min-w-0">
        <h1 className="text-[24px] font-semibold leading-tight">{ar ? <span className="ar">{ar}</span> : title}{ar && <span className="ms-2 text-sm font-normal text-faint">{title}</span>}</h1>
        {sub && <p className="mt-1.5 max-w-3xl text-[14px] text-muted">{sub}</p>}
      </div>
      {right && <div className="flex min-w-0 max-w-full flex-wrap items-center gap-3">{right}</div>}
    </div>
  );
}

export function SimLabel({ className }: { className?: string }) {
  const tr = useT();
  return (
    <Badge tone="violet" className={clsx("whitespace-normal text-start", className)}>
      <i aria-hidden className="h-1.5 w-1.5 shrink-0 rounded-full bg-sim" />
      {tr("common.simulated")}
    </Badge>
  );
}

/** A number inside text: isolated left-to-right so it never swaps with its unit in Arabic sentences. */
export function Num({ children, className }: { children: React.ReactNode; className?: string }) {
  return <bdi dir="ltr" className={clsx("num", className)}>{children}</bdi>;
}

/** Button classes, also for links that should look like a button (never nest a button in a link). */
export const btnClass = (variant: "primary" | "ghost" = "primary", className?: string) => clsx(
  "inline-flex h-8 items-center justify-center gap-1.5 whitespace-nowrap rounded-md px-3 text-[13px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-40",
  variant === "primary"
    ? "bg-ink text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.12)] hover:bg-[#383838]"
    : "border border-line bg-panel text-ink shadow-card hover:border-line-strong hover:bg-subtle",
  className);

export function Btn({ className, variant = "primary", ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" }) {
  return <button {...p} className={btnClass(variant, className)} />;
}

export function Loading({ q }: { q: { isLoading: boolean; error: unknown } }) {
  const tr = useT();
  if (q.isLoading) return (
    <div className="space-y-4" aria-busy>
      <div className="h-7 w-64 animate-pulse motion-reduce:animate-none rounded-md bg-subtle" />
      <div className="grid gap-4 md:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="h-28 animate-pulse motion-reduce:animate-none rounded-lg bg-subtle" />)}</div>
      <div className="h-64 animate-pulse motion-reduce:animate-none rounded-lg bg-subtle" />
    </div>
  );
  if (q.error) return <div className="rounded-lg border border-[#f8d3d4] bg-[#fdecec] p-4 text-sm text-no">{tr("common.couldNotLoad")}: {String(q.error)}</div>;
  return null;
}

/** A chart's data as a table for screen readers (the chart itself is hidden from them). WCAG 1.1.1. */
export function ChartAlt({ caption, head, rows }: { caption: string; head: string[]; rows: (string | number)[][] }) {
  return (
    // The wrapper is what is visually hidden: a table would grow to its content width and widen the page.
    <div className="relative"><div className="sr-only">
      <table>
        <caption>{caption}</caption>
        <thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => (j === 0 ? <th key={j} scope="row">{c}</th> : <td key={j}>{c}</td>))}</tr>)}</tbody>
      </table>
    </div></div>
  );
}

// Colour bar plus a text summary for screen readers (colour alone carries no information, WCAG 1.4.1).
export function DecisionBar({ counts, thin }: { counts: Record<Decision, number>; thin?: boolean }) {
  const tr = useT();
  const shown = (["interested", "maybe", "no"] as Decision[]).filter((d) => counts[d] > 0);
  const text = (d: Decision) => `${tr(decKey(d))} ${Math.round(counts[d])}%`;
  return (
    // relative: keeps the visually hidden text inside the bar, so it cannot widen a scrolling table or the page.
    <div className="relative w-full">
      <div aria-hidden className={clsx("flex w-full gap-[2px]", thin ? "h-1.5" : "h-2")}>
        {shown.map((d) => (
          <div key={d} className="rounded-full" style={{ width: `${counts[d]}%`, background: DEC_COLOR[d] }} title={text(d)} />
        ))}
      </div>
      <span className="sr-only">{shown.map(text).join(", ")}</span>
    </div>
  );
}

export function DecisionLegend() {
  const { lang } = useLang();
  const tr = useT();
  return (
    <div className="flex items-center gap-3 text-[12px] text-muted">
      {(["interested", "maybe", "no"] as Decision[]).map((d) => (
        <span key={d} className="inline-flex items-center gap-1.5"><i aria-hidden className="h-2 w-2 rounded-full" style={{ background: DEC_COLOR[d] }} />{lang === "ar" ? <span className="ar">{DEC_AR[d]}</span> : tr(decKey(d))}</span>
      ))}
    </div>
  );
}
