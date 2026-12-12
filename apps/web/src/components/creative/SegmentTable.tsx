"use client";
import { useState } from "react";
import clsx from "clsx";
import type { CreativeRow } from "@ses/api-client";
import { Prov } from "@/components/ui";

// Segment reaction per creative: stated intent with its interval and comprehension, one tab per segment dimension.
export function SegmentTable({ rows }: { rows: CreativeRow[] }) {
  const dims = Object.keys(rows[0]?.segments ?? {});
  const [dim, setDim] = useState(dims[0] ?? "");
  if (!dims.length) return <p className="text-sm text-muted">No segment breakdown in this result.</p>;
  const segs = rows[0].segments[dim]?.map((s) => s.segment) ?? [];
  const allUnsupported = rows.every((r) => (r.segments[dim] ?? []).every((s) => !s.supported));
  return (
    <div>
      <div role="tablist" aria-label="Segment" className="mb-3 flex flex-wrap gap-1 border-b border-line">
        {dims.map((d) => (
          <button key={d} role="tab" aria-selected={d === dim} onClick={() => setDim(d)}
            className={clsx("-mb-px border-b-2 px-3 py-1.5 text-[12.5px]", d === dim ? "border-brand font-medium text-ink" : "border-transparent text-muted hover:text-ink")}>{d}</button>
        ))}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[520px] text-[12.5px]">
          <thead>
            <tr className="text-start text-[11.5px] text-faint">
              <th className="py-1.5 pe-3 text-start font-medium">Segment</th>
              {rows.map((r) => <th key={r.creative_id} className="py-1.5 pe-3 text-start font-medium">{r.name}</th>)}
            </tr>
          </thead>
          <tbody>
            {segs.map((seg) => (
              <tr key={seg} className="border-t border-line">
                <td className="py-2 pe-3 text-muted">{seg}</td>
                {rows.map((r) => {
                  const s = r.segments[dim]?.find((x) => x.segment === seg);
                  if (!s) return <td key={r.creative_id} className="py-2 pe-3 text-faint">—</td>;
                  return (
                    <td key={r.creative_id} className={clsx("py-2 pe-3", !s.supported && "text-faint")}>
                      <span className="num">stated intent {s.stated_intent_pct}%</span>{" "}
                      <span className="num text-[11px] text-faint">({s.ci[0]}–{s.ci[1]}%)</span>
                      <span className="block text-[11px] text-faint">n={s.n} · comprehension <span className="num">{Math.round(s.comprehension * 100)}</span>
                        {!s.supported && " · n < 10, too few to read"}</span>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 flex items-center gap-2 text-[11px] text-muted">
        <Prov status="derived" source="segment stated intent from the behaviour model; comprehension from the creative rubric" />
        {allUnsupported ? "Every segment here is too small to read: raise the sample size." : "Grey rows have fewer than 10 households."}
      </p>
    </div>
  );
}
