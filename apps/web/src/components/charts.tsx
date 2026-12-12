"use client";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Run } from "@ses/api-client";
import { useT } from "@/lib/i18n";
import { ChartAlt } from "@/components/ui";

export const SCEN_COLORS = ["#6929c4", "#1192e8", "#005d5d", "#9f1853", "#fa4d56", "#570408"]; // Carbon categorical sequence

/** Price response: share of agents whose WTP covers each price (derived from the simulation). */
export function PriceResponse({ run, only }: { run: Run; only?: number }) {
  const tr = useT();
  const prices = run.variants[0].summary.price_curve.map((p) => p.price);
  const data = prices.map((price, i) => {
    const row: Record<string, number> = { price };
    run.variants.forEach((v, vi) => { if (only === undefined || only === vi) row[`s${vi}`] = v.summary.price_curve[i]?.accept_pct; });
    return row;
  });
  // Axes stay left-to-right in Arabic too (numbers read LTR); only the labels are translated.
  return (
    <>
    <ChartAlt caption={tr("charts.priceAlt")} head={[tr("charts.price"), ...run.variants.filter((_, vi) => only === undefined || only === vi).map((v) => v.brief.scenario_name)]}
      rows={data.map((row) => [row.price, ...run.variants.map((_, vi) => vi).filter((vi) => only === undefined || only === vi).map((vi) => `${row[`s${vi}`] ?? "—"}%`)])} />
    <div dir="ltr" aria-hidden><ResponsiveContainer width="100%" height={260}>
      <LineChart accessibilityLayer={false} data={data} margin={{ top: 8, right: 16, left: -12, bottom: 4 }}>
        <CartesianGrid stroke="#f0f0f0" />
        <XAxis dataKey="price" tick={{ fontSize: 11 }} unit={` ${tr("bi.egp")}`} />
        <YAxis tick={{ fontSize: 11 }} unit="%" domain={[0, 100]} />
        <Tooltip formatter={(v) => `${v}%`} labelFormatter={(l) => tr("charts.priceLabel", { p: String(l) })} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        {run.variants.map((v, vi) => (only === undefined || only === vi) && (
          <Line key={v.brief.scenario_id} dataKey={`s${vi}`} name={v.brief.scenario_name} isAnimationActive={false} stroke={SCEN_COLORS[vi % 6]} dot={false} strokeWidth={2} />
        ))}
        {run.variants.map((v, vi) => (only === undefined || only === vi) && (
          <ReferenceLine key={"r" + vi} x={v.brief.price} stroke={SCEN_COLORS[vi % 6]} strokeDasharray="3 3" />
        ))}
      </LineChart>
    </ResponsiveContainer></div>
    </>
  );
}
