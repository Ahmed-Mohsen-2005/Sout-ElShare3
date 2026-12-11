"use client";
import type { CreativeDimension, CreativeRow } from "@ses/api-client";
import { Prov } from "@/components/ui";

// Rubric scores 0-1, shown 0-100. All are assumptions from a fixed rubric over observed cues.
export const DIMENSIONS: { key: CreativeDimension; label: string; inverse?: boolean }[] = [
  { key: "clarity", label: "Clarity" },
  { key: "comprehension", label: "Comprehension" },
  { key: "language_ambiguity", label: "Language ambiguity (lower is better)" },
  { key: "relevance", label: "Relevance" },
  { key: "credibility", label: "Credibility" },
  { key: "emotional_appeal", label: "Emotional appeal" },
  { key: "differentiation", label: "Differentiation" },
  { key: "purchase_motivation", label: "Purchase motivation" },
  { key: "memorability_proxy", label: "Memorability (model proxy, not measured)" },
];

export const rubricSource = (row: CreativeRow, rubric = "creative-rubric-1.0") => `creative rubric (${rubric}), ${row.method_key}`;

export function DimensionBars({ row, rubric }: { row: CreativeRow; rubric?: string }) {
  const src = rubricSource(row, rubric);
  return (
    <div>
      <div className="mb-2 flex items-center justify-between text-[12px] text-muted">
        <span>Message rubric scores (0-100)</span><Prov status="assumption" source={src} />
      </div>
      <ul className="space-y-1.5">
        {DIMENSIONS.map((d) => {
          const v = row.dimensions[d.key];
          const pct = typeof v === "number" ? Math.round(v * 100) : null;
          return (
            <li key={d.key} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)_2.5rem] items-center gap-2 text-[12px]">
              <span className="truncate text-muted" title={d.label}>{d.label}</span>
              <span className="h-1.5 rounded-full bg-subtle" aria-hidden>
                <span className="block h-full rounded-full bg-[#8e6fd8]" style={{ width: `${pct ?? 0}%` }} />
              </span>
              <span className="num text-end text-ink" aria-label={`${d.label}: ${pct ?? "missing"}`}>{pct ?? "—"}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
