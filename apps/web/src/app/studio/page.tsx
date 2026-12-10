"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Plus, Sparkles, Trash2, Play } from "lucide-react";
import type { ScenarioInput, StudyInput } from "@ses/api-client";
import { Btn, Card, PageHeader, Prov } from "@/components/ui";
import { api } from "@/lib/api";
import { queryClient, useMeta, useRunId } from "@/lib/run";

const DEFAULT: StudyInput = {
  product: "تطبيق توصيل بقالة (Grocery delivery app)", business_question: "Which delivery fee should we launch with?",
  category: "food", governorate: "dakahlia", area: "mix", city: "", notes: "", price_a: 10, price_b: 5, unit: "per_purchase",
  purchases_per_month: 4, channel: "online", reference_price: null, n: 50, rounds: 3, repeats: 0, conversion_rate: 0.3, engine: "auto", seed: 7,
  scenarios: [{ name: "Baseline: 10 EGP", price: 10, discount_pct: 0, channel: null, message: "" }, { name: "Lower fee: 5 EGP", price: 5, discount_pct: 0, channel: null, message: "" }],
};

const inp = "w-full min-w-0 rounded-md border border-line bg-panel px-3 py-2 text-[13.5px] shadow-card outline-none transition-colors placeholder:text-faint hover:border-line-strong focus:border-brand focus:ring-3 focus:ring-brand/15";

function Field({ label, children, status }: { label: string; children: React.ReactNode; status?: "assumption" | "derived" }) {
  return <label className="block text-[12.5px] font-medium text-muted"><span className="flex items-center justify-between gap-2">{label}{status && <Prov status={status} />}</span><div className="mt-1.5 font-normal text-ink">{children}</div></label>;
}

export default function Studio() {
  const meta = useMeta();
  const router = useRouter();
  const { setRunId } = useRunId();
  const [brief, setBrief] = useState("تطبيق توصيل بقالة في المنصورة، رسوم التوصيل 10 جنيه للطلب، للأسر. قارن مع 5 جنيه.");
  const [f, setF] = useState<StudyInput>(DEFAULT);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState("");
  const [approved, setApproved] = useState(false);
  const set = <K extends keyof StudyInput>(k: K, v: StudyInput[K]) => { setF((x) => ({ ...x, [k]: v })); setApproved(false); };
  const setSc = (i: number, patch: Partial<ScenarioInput>) => set("scenarios", f.scenarios.map((s, j) => (j === i ? { ...s, ...patch } : s)));
  useEffect(() => { if (meta.data && !meta.data.llm_available && f.engine === "llm") set("engine", "rules"); }, [meta.data]); // eslint-disable-line

  const offline = api.isOffline;
  const llm = f.engine === "llm" || (f.engine === "auto" && !!meta.data?.llm_available);
  const repeats = f.repeats || (llm ? 1 : 3);
  const calls = llm ? f.n * f.scenarios.length * (f.rounds + 1) * repeats : 0;
  const missing = [
    !f.business_question && "Business question is empty: say what decision this study informs.",
    f.reference_price == null && "No reference price: what do people pay today for the closest alternative?",
    !llm && f.scenarios.some((s) => s.message) && "Ad messages are ignored by the rules engine; use the LLM engine to test them.",
    f.n < 100 && `Sample of ${f.n} agents: intervals will be wide; use 100+ for segment reads.`,
    f.scenarios.length < 2 && "Add at least one alternative to compare against the baseline.",
  ].filter(Boolean) as string[];

  const parse = async () => {
    setBusy("Brief agent is reading your idea…"); setMsg("");
    try {
      const { parsed_by, ...p } = await api.parseBrief(brief);
      setF((x) => ({ ...x, ...p, scenarios: [
        { name: `Baseline: ${p.price_a} EGP`, price: Number(p.price_a), discount_pct: 0, channel: null, message: "" },
        { name: `Alternative: ${p.price_b} EGP`, price: Number(p.price_b), discount_pct: 0, channel: null, message: "" }] }));
      setMsg(parsed_by === "llm" ? "Extracted by the brief agent. Check every field." : `Extracted with simple rules (${parsed_by}). Check every field.`);
    } catch (e) { setMsg(String(e)); }
    setBusy(""); setApproved(false);
  };
  const run = async () => {
    setBusy(`Sampling ${f.n} synthetic households and running ${f.scenarios.length} scenarios × ${f.rounds} word-of-mouth rounds…`); setMsg("");
    try {
      const r = await api.runStudy({ ...f, price_a: f.scenarios[0]?.price ?? f.price_a, price_b: f.scenarios[1]?.price ?? f.price_b });
      await queryClient.invalidateQueries({ queryKey: ["runs"] });
      if (r.run_id) { queryClient.setQueryData(["run", r.run_id], r); setRunId(r.run_id); }
      router.push("/simulation/");
    } catch (e) { setMsg(String(e)); }
    setBusy("");
  };

  return (
    <>
      <PageHeader title="Research Studio" sub="Describe the offer in Arabic, English or Franco. The brief agent fills the study; you check, edit, approve and run." />
      {offline && <div className="mb-4 border-s-2 border-accent bg-panel p-3 text-sm">The API is offline, so parsing and running are disabled. Start it with <code>uvicorn services.api.app.main:app --port 8000</code>. The other screens show the cached demo run.</div>}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-6 lg:col-span-8">
          <Card title="1. Brief">
            <textarea dir="auto" className={`${inp} ar h-24`} value={brief} onChange={(e) => setBrief(e.target.value)} />
            <div className="mt-2 flex items-center gap-3">
              <Btn onClick={parse} disabled={!!busy || offline}><Sparkles size={14} />Extract study</Btn>
              {msg && <span className="text-xs text-muted">{msg}</span>}
            </div>
          </Card>
          <Card title="2. Study fields (editable)">
            <div className="grid gap-4 md:grid-cols-3">
              <Field label="Product / service"><input className={inp} dir="auto" value={f.product} onChange={(e) => set("product", e.target.value)} /></Field>
              <div className="md:col-span-2"><Field label="Business question"><input className={inp} value={f.business_question} onChange={(e) => set("business_question", e.target.value)} /></Field></div>
              <Field label="Spending category">
                <select className={inp} value={f.category} onChange={(e) => set("category", e.target.value)}>
                  {meta.data?.categories.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
                </select></Field>
              <Field label="Unit">
                <select className={inp} value={f.unit} onChange={(e) => set("unit", e.target.value as StudyInput["unit"])}>
                  {meta.data?.units.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
                </select></Field>
              <Field label="Purchases per month" status="assumption"><input type="number" className={inp} value={f.purchases_per_month} onChange={(e) => set("purchases_per_month", Number(e.target.value))} /></Field>
              <Field label="Channel">
                <select className={inp} value={f.channel} onChange={(e) => set("channel", e.target.value as StudyInput["channel"])}>
                  {meta.data?.channels.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
                </select></Field>
              <Field label="Reference price today (EGP)"><input type="number" className={inp} value={f.reference_price ?? ""} placeholder="not stated" onChange={(e) => set("reference_price", e.target.value === "" ? null : Number(e.target.value))} /></Field>
              <Field label="Intent → purchase rate" status="assumption"><input type="number" step={0.05} className={inp} value={f.conversion_rate} onChange={(e) => set("conversion_rate", Number(e.target.value))} /></Field>
            </div>
          </Card>
          <Card title="3. Audience and sample plan">
            <div className="grid gap-4 md:grid-cols-4">
              <Field label="Governorate">
                <select className={inp} value={f.governorate} onChange={(e) => set("governorate", e.target.value)}>
                  {meta.data?.governorates.map((g) => <option key={g.key} value={g.key}>{g.name}</option>)}
                </select></Field>
              <Field label="Area">
                <select className={inp} value={f.area} onChange={(e) => set("area", e.target.value as StudyInput["area"])}>
                  <option value="mix">Urban + rural (census mix)</option><option value="urban">Urban only</option><option value="rural">Rural only</option>
                </select></Field>
              <Field label={`Agents (max ${meta.data?.max_agents ?? 1000})`}><input type="number" className={inp} value={f.n} onChange={(e) => set("n", Number(e.target.value))} /></Field>
              <Field label="Word-of-mouth rounds"><input type="number" min={0} max={5} className={inp} value={f.rounds} onChange={(e) => set("rounds", Number(e.target.value))} /></Field>
              <Field label="Engine">
                <select className={inp} value={f.engine} onChange={(e) => set("engine", e.target.value as StudyInput["engine"])}>
                  <option value="auto">auto</option><option value="rules">rules (free)</option>
                  <option value="llm" disabled={!meta.data?.llm_available}>LLM agents{meta.data?.llm_available ? "" : " (no key set)"}</option>
                </select></Field>
              <Field label="Seed"><input type="number" className={inp} value={f.seed} onChange={(e) => set("seed", Number(e.target.value))} /></Field>
            </div>
            <p className="mt-2 text-[11px] text-muted">Households are sampled from HIECS 2021/22 strata and Census 2017 shares for the chosen place. Governorate results inherit regional survey precision.</p>
          </Card>
          <Card title="4. Scenario matrix" right={<Btn variant="ghost" disabled={f.scenarios.length >= 6} onClick={() => set("scenarios", [...f.scenarios, { name: `Alternative ${f.scenarios.length}`, price: f.scenarios[0]?.price ?? 10, discount_pct: 0, channel: null, message: "" }])}><Plus size={14} />Add</Btn>}>
            <table className="w-full text-sm">
              <thead><tr className="text-xs text-muted"><th className="text-start">Name</th><th className="text-start">Price</th><th className="text-start">Discount %</th><th className="text-start">Channel</th><th className="text-start">Ad message</th><th /></tr></thead>
              <tbody>{f.scenarios.map((s, i) => (
                <tr key={i} className="border-t border-line">
                  <td className="py-1.5 pe-2"><input className={inp} value={s.name} onChange={(e) => setSc(i, { name: e.target.value })} />{i === 0 && <span className="text-[10px] text-muted">baseline</span>}</td>
                  <td className="pe-2"><input type="number" className={`${inp} w-20`} value={s.price} onChange={(e) => setSc(i, { price: Number(e.target.value) })} /></td>
                  <td className="pe-2"><input type="number" className={`${inp} w-16`} value={s.discount_pct ?? 0} onChange={(e) => setSc(i, { discount_pct: Number(e.target.value) })} /></td>
                  <td className="pe-2"><select className={inp} value={s.channel ?? ""} onChange={(e) => setSc(i, { channel: (e.target.value || null) as ScenarioInput["channel"] })}>
                    <option value="">same as study</option>{meta.data?.channels.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select></td>
                  <td className="pe-2"><input dir="auto" className={inp} value={s.message ?? ""} onChange={(e) => setSc(i, { message: e.target.value })} /></td>
                  <td>{i > 0 && <button onClick={() => set("scenarios", f.scenarios.filter((_, j) => j !== i))}><Trash2 size={14} className="text-muted" /></button>}</td>
                </tr>))}
              </tbody>
            </table>
          </Card>
        </div>
        <div className="space-y-6 lg:col-span-4">
          <Card title="Hypotheses">
            <p className="text-sm text-muted">The study designer agent (M1-09) will propose hypotheses here. For now the scenario matrix states them: each alternative tests whether its changed variable moves stated intent versus the baseline.</p>
          </Card>
          <Card title="Missing information">
            {missing.length ? <ul className="list-disc space-y-1 ps-5 text-sm">{missing.map((m) => <li key={m}>{m}</li>)}</ul> : <p className="text-sm text-yes">Nothing obvious missing.</p>}
          </Card>
          <Card title="Cost and compute estimate">
            <dl className="grid grid-cols-2 gap-y-1 text-sm">
              <dt className="text-muted">Engine</dt><dd>{llm ? `LLM (${meta.data?.model})` : "rules (free)"}</dd>
              <dt className="text-muted">Agent reactions</dt><dd className="tabular-nums">{(f.n * f.scenarios.length * (f.rounds + 1) * repeats).toLocaleString()}</dd>
              <dt className="text-muted">LLM calls</dt><dd className="tabular-nums">{calls.toLocaleString()}</dd>
              <dt className="text-muted">Repeats (stability)</dt><dd>{repeats}</dd>
            </dl>
            <p className="mt-2 text-[11px] text-muted">Call count is an upper bound from the study settings; money cost depends on the provider price list (M1-10).</p>
          </Card>
          <Card title="5. Approve and run">
            <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={approved} onChange={(e) => setApproved(e.target.checked)} />
              I checked the fields. Results are simulated screening evidence, not survey data.</label>
            <Btn className="mt-3 w-full justify-center" disabled={!approved || !!busy || offline || f.scenarios.length < 1} onClick={run}><Play size={14} />Run study</Btn>
            {busy && <p className="mt-2 text-xs text-brand">{busy}</p>}
          </Card>
        </div>
      </div>
    </>
  );
}
