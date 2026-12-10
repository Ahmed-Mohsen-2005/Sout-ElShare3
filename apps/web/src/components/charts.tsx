"use client";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Run } from "@ses/api-client";

export const SCEN_COLORS = ["#0f4c5c", "#e0a526", "#7a4fd0", "#c0392b", "#1f8a5b", "#5d6b76"];

/** Price response: share of agents whose WTP covers each price (derived from the simulation). */
export function PriceResponse({ run, only }: { run: Run; only?: number }) {
  const prices = run.variants[0].summary.price_curve.map((p) => p.price);
  const data = prices.map((price, i) => {
    const row: Record<string, number> = { price };
    run.variants.forEach((v, vi) => { if (only === undefined || only === vi) row[`s${vi}`] = v.summary.price_curve[i]?.accept_pct; });
    return row;
  });
  return (
    <ResponsiveContainer width="100%" height={260}>
      <LineChart data={data} margin={{ top: 8, right: 16, left: -12, bottom: 4 }}>
        <CartesianGrid stroke="#eee9de" />
        <XAxis dataKey="price" tick={{ fontSize: 11 }} unit=" EGP" />
        <YAxis tick={{ fontSize: 11 }} unit="%" domain={[0, 100]} />
        <Tooltip formatter={(v) => `${v}%`} labelFormatter={(l) => `price ${l} EGP`} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        {run.variants.map((v, vi) => (only === undefined || only === vi) && (
          <Line key={v.brief.scenario_id} dataKey={`s${vi}`} name={v.brief.scenario_name} isAnimationActive={false} stroke={SCEN_COLORS[vi % 6]} dot={false} strokeWidth={2} />
        ))}
        {run.variants.map((v, vi) => (only === undefined || only === vi) && (
          <ReferenceLine key={"r" + vi} x={v.brief.price} stroke={SCEN_COLORS[vi % 6]} strokeDasharray="3 3" />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
