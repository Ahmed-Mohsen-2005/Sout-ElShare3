"use client";
import type { CreativeDimension, CreativeRow } from "@ses/api-client";
import { Prov } from "@/components/ui";
import { useT } from "@/lib/i18n";
import type { MessageKey } from "@/lib/messages";

// Rubric scores 0-1, shown 0-100. All are assumptions from a fixed rubric over observed cues.
export const DIMENSIONS: { key: CreativeDimension; label: MessageKey }[] = [
  { key: "clarity", label: "cdim.clarity" },
  { key: "comprehension", label: "cdim.comprehension" },
  { key: "language_ambiguity", label: "cdim.language_ambiguity" },
  { key: "relevance", label: "cdim.relevance" },
  { key: "credibility", label: "cdim.credibility" },
  { key: "emotional_appeal", label: "cdim.emotional_appeal" },
  { key: "differentiation", label: "cdim.differentiation" },
  { key: "purchase_motivation", label: "cdim.purchase_motivation" },
  { key: "memorability_proxy", label: "cdim.memorability_proxy" },
];

export const rubricSource = (row: CreativeRow, rubric = "creative-rubric-1.0") => `creative rubric (${rubric}), ${row.method_key}`;

export function DimensionBars({ row, rubric }: { row: CreativeRow; rubric?: string }) {
  const tr = useT();
  const src = rubricSource(row, rubric);
  return (
    <div>
      <div className="mb-2 flex items-center justify-between text-[12px] text-muted">
        <span>{tr("cdim.title")}</span><Prov status="assumption" source={src} />
      </div>
      <ul className="space-y-1.5">
        {DIMENSIONS.map((d) => {
          const v = row.dimensions[d.key];
          const pct = typeof v === "number" ? Math.round(v * 100) : null;
          const label = tr(d.label);
          return (
            <li key={d.key} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)_2.5rem] items-center gap-2 text-[12px]">
              <span className="truncate text-muted" title={label}>{label}</span>
              <span className="h-1.5 rounded-full bg-subtle" aria-hidden>
                <span className="block h-full rounded-full bg-[#8e6fd8]" style={{ width: `${pct ?? 0}%` }} />
              </span>
              <span className="num text-end text-ink" aria-label={`${label}: ${pct ?? tr("prov.missing")}`}>{pct ?? "—"}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
