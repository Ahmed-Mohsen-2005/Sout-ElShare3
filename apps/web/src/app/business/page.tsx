"use client";
import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Run } from "@ses/api-client";
import { Badge, Card, Loading, PageHeader, Prov, SimLabel, Stat } from "@/components/ui";
import { PriceResponse, SCEN_COLORS } from "@/components/charts";
import { useRun } from "@/lib/run";
import { bestVariant, segStated } from "@/lib/derive";
import { PROXY_METHOD, rankScenarios, scenarioRows, type RankMetric } from "@/lib/ranking";

export default function BusinessPage() {
  const q = useRun();
  if (!q.data) return <Loading q={q} />;
  return <BI run={q.data} key={q.data.run_id ?? "demo"} />;
}

function NumIn({ label, value, onChange, step = 1, suffix }: { label: string; value: number; onChange: (n: number) => void; step?: number; suffix?: string }) {
  return (
    <label className="block text-xs text-muted">
      <span className="flex items-center gap-1">{label} <Prov status="assumption" source="entered by you" /></span>
      <div className="mt-1 flex items-center gap-1">
        <input type="number" step={step} value={value} onChange={(e) => onChange(Number(e.target.value))}
          className="w-full rounded-md border border-line bg-panel px-2 py-1 text-sm text-ink tabular-nums" />
        {suffix && <span className="text-xs">{suffix}</span>}
      </div>
    </label>
  );
}

function BI({ run }: { run: Run }) {
  const [vi, setVi] = useState(bestVariant(run));
  const v = run.variants[vi];
  const s = v.summary;
  const [segKey, setSegKey] = useState(Object.keys(s.segments)[0]);

  // Financial model: every input is an editable assumption; outputs are arithmetic on them plus the simulated intent.
  const [reach, setReach] = useState(10000);
  const [conv, setConv] = useState(Math.round((run.study.conversion_rate ?? 0.3) * 100));
  const [ppm, setPpm] = useState(v.brief.purchases_per_month || 1);
  const [unitCost, setUnitCost] = useState(Math.round(v.brief.price * 0.6 * 10) / 10);
  const [fixed, setFixed] = useState(50000);
  const [metric, setMetric] = useState<RankMetric>("stated_intent");
  const intent = (s.measures.stated_intent_pct.value ?? 0) / 100;
  const price = v.brief.price;
  const buyers = reach * intent * (conv / 100);
  const orders = buyers * ppm;
  const revenue = orders * price;
  const margin = price - unitCost;
  const contribution = orders * margin;
  const profit = contribution - fixed;
  const perHousehold = intent * (conv / 100) * ppm * margin;
  const breakEvenReach = perHousehold > 0 ? Math.ceil(fixed / perHousehold) : null;

  const wtp = useMemo(() => {
    const final = v.rounds[v.rounds.length - 1];
    const vals = Object.values(final).map((r) => r.wtp_egp);
    const max = Math.max(price * 2, ...vals);
    const bins = 10, w = max / bins;
    return Array.from({ length: bins }, (_, i) => ({
      bin: `${Math.round(i * w)}–${Math.round((i + 1) * w)}`, lo: i * w,
      n: vals.filter((x) => x >= i * w && (i === bins - 1 ? x <= max : x < (i + 1) * w)).length,
    }));
  }, [v, price]);

  const motivations = useMemo(() => {
    const final = v.rounds[v.rounds.length - 1];
    const yes = Object.values(final).filter((r) => r.decision === "interested");
    const c: Record<string, number> = {};
    yes.forEach((r) => { const k = r.reason.split(/[،,.]/)[0].trim(); c[k] = (c[k] ?? 0) + 1; });
    return Object.entries(c).sort((a, b) => b[1] - a[1]).slice(0, 5);
  }, [v]);

  const ranking = useMemo(() => rankScenarios(scenarioRows(run), metric), [run, metric]);
  const intentMethod = s.measures.stated_intent_pct.method;
  const fmt = (n: number) => Math.round(n).toLocaleString("en-US");

  return (
    <>
      <PageHeader title="Business Intelligence" sub="Decision view of the simulated panel. Simulation numbers are derived; money numbers are your assumptions applied to them."
        right={<SimLabel />} />
      <div role="tablist" className="mb-4 flex flex-wrap border-b border-line">
        {run.variants.map((x, i) => (
          <button key={x.brief.scenario_id} onClick={() => setVi(i)}
            role="tab" aria-selected={i === vi} className={`-mb-px border-b-2 px-3 py-2 text-[13px] ${i === vi ? "border-brand font-medium text-ink" : "border-transparent text-muted hover:text-ink"}`}>{x.brief.scenario_name}</button>
        ))}
      </div>
      <div className="grid gap-4 md:grid-cols-5">
        <Stat tint="blue" label="Interest" value={s.measures.interest_pct.value} unit="%" status="derived" method={s.measures.interest_pct.method} />
        <Stat tint="violet" label="Stated intent" value={s.measures.stated_intent_pct.value} unit="%" status="derived" method={s.measures.stated_intent_pct.method} hint={`95% CI ${s.interested_ci[0]}–${s.interested_ci[1]}%`} />
        <Stat tint="green" label="Modelled conversion" value={s.measures.modelled_conversion_pct.value} unit="%" status="assumption" method={s.measures.modelled_conversion_pct.method} />
        <Stat label="Median WTP" value={s.median_wtp} unit=" EGP" status="derived" method="median willingness to pay of simulated agents, final round" hint={`price ${price} EGP`} />
        <Stat label="Confidence" value={<span className="capitalize">{s.confidence.label}</span>} status="derived" method={s.confidence.reasons.join("\n")} hint={`rubric ${s.confidence.rubric}`} />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-5" title="Scenario ranking"
          right={
            <div role="radiogroup" aria-label="Rank by" className="flex items-center rounded-md bg-subtle p-0.5 text-[12px]">
              {([["stated_intent", "Stated intent"], ["revenue_proxy", "Revenue proxy"]] as const).map(([k, label]) => (
                <button key={k} role="radio" aria-checked={metric === k} onClick={() => setMetric(k)}
                  className={`h-7 rounded-[5px] px-2.5 font-medium transition-colors ${metric === k ? "bg-panel text-ink shadow-card ring-1 ring-line" : "text-muted hover:text-ink"}`}>
                  {label}
                </button>
              ))}
            </div>
          }>
          <p className="mb-3 text-[12px] text-muted">
            {metric === "stated_intent"
              ? "Ranked by simulated stated intent (would buy, ≥ 4/5)."
              : "Ranked by revenue proxy = stated intent × price, EGP per person reached. Ignores cost and conversion."}
          </p>
          <ol className="space-y-4">
            {ranking.map((r, k) => {
              const val = (x: typeof r) => (metric === "stated_intent" ? x.intent : x.proxy);
              const top = Math.max(...ranking.map((x) => val(x) ?? 0), 0);
              const v0 = val(r);
              const width = v0 === null || top <= 0 ? 0 : (100 * v0) / top;
              return (
                <li key={r.i}>
                  <div className="flex items-baseline justify-between gap-3 text-[13.5px]">
                    <span className="flex min-w-0 items-center gap-2">
                      <span className="num w-4 text-[12px] text-faint">{k + 1}</span>
                      <span className={`truncate ${k === 0 ? "font-semibold" : ""}`}>{r.name}</span>
                      {r.i === vi && <Badge tone="blue">selected</Badge>}
                    </span>
                    <span className="num inline-flex shrink-0 items-baseline gap-1.5 text-[12px] text-faint">
                      <span className={metric === "stated_intent" ? "text-[13.5px] font-semibold text-ink" : ""}>{r.intent === null ? "—" : `${r.intent}%`}</span>
                      <Prov compact status={r.intent === null ? "missing" : "derived"} source={intentMethod} />
                      <span>·</span>
                      <span className={metric === "revenue_proxy" ? "text-[13.5px] font-semibold text-ink" : ""}>{r.proxy === null ? "—" : `${r.proxy} EGP`}</span>
                      <Prov compact status={r.proxy === null ? "missing" : "derived"} source={PROXY_METHOD} />
                      <span>· {r.conf}</span>
                    </span>
                  </div>
                  <div className="ms-6 mt-1.5 h-2 rounded-full bg-subtle">
                    <div className="h-full rounded-full" style={{ width: `${width}%`, background: k === 0 ? "#0062d1" : "#c9d7f2" }} />
                  </div>
                </li>
              );
            })}
          </ol>
        </Card>
        <Card className="lg:col-span-7" title={<>Price response <Prov status="derived" /></>}>
          <PriceResponse run={run} only={vi} />
        </Card>

        <Card className="lg:col-span-6" title={<>Segment comparison (stated intent) <Prov status="derived" /></>}
          right={<select className="rounded-md border border-line px-2 py-1 text-xs" value={segKey} onChange={(e) => setSegKey(e.target.value)}>
            {Object.keys(s.segments).map((k) => <option key={k}>{k}</option>)}</select>}>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={s.segments[segKey].map((r) => ({ ...r, value: segStated(r) }))} margin={{ top: 4, right: 8, left: -16, bottom: 4 }}>
              <CartesianGrid stroke="#f0f0f0" vertical={false} />
              <XAxis dataKey="segment" tick={{ fontSize: 11 }} />
              <YAxis unit="%" tick={{ fontSize: 11 }} />
              <Tooltip formatter={(val, _n, p) => [`${val}% (n=${(p.payload as { n: number }).n})`, "Stated intent (≥4)"]} />
              <Bar dataKey="value" name="Stated intent (≥4)" fill="#6e8fd6" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-muted">Small segments (n &lt; 10) are noisy: {s.segments[segKey].filter((r) => r.n < 10).map((r) => `${r.segment} n=${r.n}`).join(", ") || "none here"}.</p>
        </Card>
        <Card className="lg:col-span-6" title={<>WTP distribution, final round <Prov status="derived" /></>}>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={wtp} margin={{ top: 4, right: 8, left: -16, bottom: 4 }}>
              <CartesianGrid stroke="#f0f0f0" vertical={false} />
              <XAxis dataKey="bin" tick={{ fontSize: 10 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
              <Tooltip formatter={(val) => [`${val} agents`, "WTP (EGP)"]} />
              <Bar dataKey="n" radius={[4, 4, 0, 0]}>
                {wtp.map((b) => <Cell key={b.bin} fill={b.lo >= price ? "#198038" : "#c6c6c6"} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-muted">Green bins: WTP at or above the price of {price} EGP.</p>
        </Card>

        <Card className="lg:col-span-6" title={<>Objections <Prov status="derived" /></>}>
          {s.objections.map((o) => (
            <div key={o.key} className="mb-2">
              <div className="flex justify-between text-sm"><span className="ar">{o.label}</span><span className="tabular-nums text-muted">{o.pct}%</span></div>
              <div className="h-1.5 rounded bg-line"><div className="h-full rounded bg-no" style={{ width: `${o.pct}%` }} /></div>
            </div>
          ))}
        </Card>
        <Card className="lg:col-span-6" title={<>Motivations (interested agents) <Prov status="derived" source="grouped by opening phrase of the agent's reason" /></>}>
          {motivations.length ? motivations.map(([k, c]) => (
            <div key={k} className="mb-1.5 flex justify-between gap-3 text-sm"><span dir="rtl" className="ar">{k}</span><span className="text-muted">{c}</span></div>
          )) : <p className="text-sm text-muted">No interested agents in this scenario.</p>}
        </Card>

        <Card className="lg:col-span-12" title="Financial model (editable assumptions)">
          <div className="grid gap-4 md:grid-cols-5">
            <NumIn label="Households reached / month" value={reach} onChange={setReach} step={500} />
            <NumIn label="Intent → purchase rate" value={conv} onChange={setConv} suffix="%" />
            <NumIn label="Orders per buyer / month" value={ppm} onChange={setPpm} step={0.5} />
            <NumIn label="Unit cost per order" value={unitCost} onChange={setUnitCost} step={0.5} suffix="EGP" />
            <NumIn label="Fixed cost / month" value={fixed} onChange={setFixed} step={5000} suffix="EGP" />
          </div>
          <div className="mt-4 grid gap-3 md:grid-cols-5">
            {[
              ["Buyers / month", fmt(buyers)],
              ["Orders / month", fmt(orders)],
              ["Revenue / month", `${fmt(revenue)} EGP`],
              ["Profit / month", `${fmt(profit)} EGP`],
              ["Break-even reach", breakEvenReach === null ? "never (price ≤ unit cost)" : `${fmt(breakEvenReach)} households`],
            ].map(([l, val]) => (
              <div key={l} className="rounded-lg bg-bg p-3">
                <div className="text-xs text-muted">{l}</div>
                <div className={`text-lg font-semibold tabular-nums ${l === "Profit / month" && profit < 0 ? "text-no" : ""}`}>{val}</div>
              </div>
            ))}
          </div>
          <p className="mt-3 text-[11px] text-muted">
            Formula: buyers = reach × stated intent ({s.measures.stated_intent_pct.value}%, simulated) × purchase rate; profit = orders × (price {price} − unit cost) − fixed cost.
            Default reach, unit cost and fixed cost are placeholders, not market data: replace them with your own numbers.
          </p>
        </Card>

        <Card className="lg:col-span-12" title="Recommended next steps">
          <ol className="list-decimal space-y-1 ps-5 text-sm">
            <li>Shortlist <b>{ranking[0].name}</b> ({metric === "stated_intent" ? "highest simulated stated intent" : "highest revenue proxy, stated intent × price"}{ranking[0].conf !== "high" ? `, confidence ${ranking[0].conf}` : ""}).</li>
            <li>Address the top objection in the offer: <span className="ar">{s.objections[0]?.label ?? "—"}</span>.</li>
            <li>Validate with a small real-world test (pilot or A/B offer) before committing; replace the assumed purchase rate with measured conversion.</li>
          </ol>
        </Card>
      </div>
    </>
  );
}
