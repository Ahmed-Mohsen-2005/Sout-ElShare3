"use client";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Loader2, Plus, Sparkles, Trash2 } from "lucide-react";
import type { Run } from "@ses/api-client";
import { Badge, Btn, Card, DecisionBar, DecisionLegend, Loading, PageHeader, Prov, SimLabel } from "@/components/ui";
import { api } from "@/lib/api";
import { useMeta, useRunId } from "@/lib/run";
import { readPrefs } from "@/lib/prefs";
import { t, useLang } from "@/lib/i18n";

const inp = "w-full min-w-0 rounded-md border border-line bg-panel px-3 py-2 text-[13.5px] shadow-card outline-none hover:border-line-strong focus:border-brand focus:ring-3 focus:ring-brand/15";

const CREATIVE_ASSESSMENT_READY = false; // flip when M3-11 lands

const START = [
  "اطلب بقالتك من الموبايل وتوصلك لحد البيت في ساعة.",
  "توصيل البقالة بـ 5 جنيه بس، أرخص من المواصلات.",
];

// Tests ad copy on one simulated audience: every message is a scenario with the same price, population and seed,
// so only the wording differs (blueprint 7.6). Message text is read by LLM consumer agents only.
export default function Creative() {
  const meta = useMeta();
  const { lang } = useLang();
  const { setRunId } = useRunId();
  const qc = useQueryClient();
  const [product, setProduct] = useState("تطبيق توصيل بقالة");
  const [category, setCategory] = useState("food");
  const [gov, setGov] = useState("dakahlia");
  const [price, setPrice] = useState(10);
  const [n, setN] = useState(50);
  const [msgs, setMsgs] = useState<string[]>(START);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [run, setRun] = useState<Run | null>(null);

  if (!meta.data) return <Loading q={meta} />;
  const m = meta.data;
  // Wording moves the numbers only through the creative assessment (M3-11), which scores each message's clarity,
  // credibility and appeal for the behaviour model. LLM agents (API key or local Claude CLI) only word the reactions
  // and never change a computed result, so until the assessment exists every message scores the same.
  const ready = CREATIVE_ASSESSMENT_READY;
  const filled = msgs.map((x) => x.trim()).filter(Boolean);

  async function go() {
    setBusy(true); setErr(null);
    try {
      const p = readPrefs();
      const r = await api.runStudy({
        product, business_question: "Which message makes the offer most appealing?", category, governorate: gov, area: "mix",
        price_a: price, price_b: price, unit: "per_purchase", purchases_per_month: 4, channel: "delivery", n, rounds: 3,
        scenarios: filled.map((message, i) => ({ name: `Message ${String.fromCharCode(65 + i)}`, price, message })),
        engine: m.llm_available ? "llm" : "rules", seed: p.seed,
      });
      setRun(r);
      qc.invalidateQueries({ queryKey: ["runs"] });
    } catch (e) { setErr(String((e as Error).message ?? e)); } finally { setBusy(false); }
  }

  const ranked = run ? [...run.variants].map((v, i) => ({ v, i })).sort((a, b) => b.v.summary.measures.stated_intent_pct.value! - a.v.summary.measures.stated_intent_pct.value!) : [];

  return (
    <>
      <PageHeader title={t(lang, "Creative Studio", "استوديو الإعلانات")}
        sub="Compare ad messages on the same simulated audience. Price, households and seed stay fixed, so only the wording changes."
        right={<SimLabel />} />

      {!ready && (
        <div className="mb-6 rounded-lg border border-[#fde2bf] bg-[#fff4e5] p-4 text-[13.5px] text-accent">
          Not available yet: message testing needs the creative assessment (task M3-11), which scores how clear, credible and
          appealing each message is for each household. The consumer agents, rules or LLM, never change a computed score;
          LLM agents only write the reactions. Without the assessment every message would score the same, so the page waits for it.
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Card title="Messages" sub="Egyptian Arabic or English, 2 to 6 variants">
          <ol className="space-y-3">
            {msgs.map((x, i) => (
              <li key={i} className="flex items-start gap-3">
                <span className="mt-2 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-subtle text-[12px] font-semibold text-muted ring-1 ring-line">{String.fromCharCode(65 + i)}</span>
                <textarea dir="auto" rows={2} value={x} onChange={(e) => setMsgs(msgs.map((y, j) => (j === i ? e.target.value : y)))} className={`ar ${inp}`} aria-label={`Message ${String.fromCharCode(65 + i)}`} />
                <button aria-label={`Remove message ${String.fromCharCode(65 + i)}`} disabled={msgs.length <= 2} onClick={() => setMsgs(msgs.filter((_, j) => j !== i))}
                  className="mt-1.5 grid h-8 w-8 shrink-0 place-items-center rounded-md text-faint hover:bg-subtle hover:text-no disabled:opacity-30"><Trash2 size={14} /></button>
              </li>
            ))}
          </ol>
          <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-line pt-4">
            <Btn variant="ghost" onClick={() => setMsgs([...msgs, ""])} disabled={msgs.length >= 6}><Plus size={14} /> Add message</Btn>
            <Btn onClick={go} disabled={!ready || busy || filled.length < 2}>{busy ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />} Test messages</Btn>
            {err && <span className="text-[13px] text-no">{err}</span>}
          </div>
        </Card>

        <Card title="Audience and offer">
          <div className="space-y-4 text-[13px]">
            <label className="block"><span className="mb-1.5 block font-medium">Product</span><input dir="auto" className={`ar ${inp}`} value={product} onChange={(e) => setProduct(e.target.value)} /></label>
            <label className="block"><span className="mb-1.5 block font-medium">Category</span>
              <select className={inp} value={category} onChange={(e) => setCategory(e.target.value)}>{m.categories.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select></label>
            <label className="block"><span className="mb-1.5 block font-medium">Governorate</span>
              <select className={inp} value={gov} onChange={(e) => setGov(e.target.value)}>{m.governorates.map((g) => <option key={g.key} value={g.key}>{lang === "ar" ? g.name_ar : g.name}</option>)}</select></label>
            <div className="grid grid-cols-2 gap-3">
              <label className="block"><span className="mb-1.5 block font-medium">Price (EGP)</span><input type="number" min={0} className={inp} value={price} onChange={(e) => setPrice(Number(e.target.value))} /></label>
              <label className="block"><span className="mb-1.5 block font-medium">Households</span><input type="number" min={10} max={m.max_agents} className={inp} value={n} onChange={(e) => setN(Number(e.target.value))} /></label>
            </div>
          </div>
        </Card>
      </div>

      {run && (
        <Card className="mt-6" flush title="Results" sub={`${run.study.n} simulated households · seed ${run.study.seed} · ${run.engine} engine`}
          right={run.run_id ? <Btn variant="ghost" onClick={() => { qc.setQueryData(["run", run.run_id], run); setRunId(run.run_id!); }}>Open in other screens</Btn> : null}>
          <div className="border-b border-line px-5 py-3"><DecisionLegend /></div>
          <ul className="divide-y divide-line">
            {ranked.map(({ v, i }, k) => (
              <li key={v.brief.scenario_id} className="grid gap-4 px-5 py-4 md:grid-cols-[minmax(0,1fr)_260px]">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-[13px]">
                    <span className="font-semibold">{v.brief.scenario_name}</span>
                    {k === 0 && <Badge tone="blue">highest stated intent</Badge>}
                    <Badge tone={v.summary.confidence.label === "low" ? "amber" : "gray"}>confidence: {v.summary.confidence.label}</Badge>
                  </div>
                  <p dir="rtl" className="ar mt-1.5 text-[14px]">{filled[i]}</p>
                  {v.summary.objections.length > 0 && (
                    <p className="mt-2 text-[12.5px] text-muted">Top objections: {v.summary.objections.slice(0, 3).map((o) => `${o.label} (${o.pct}%)`).join(" · ")}</p>
                  )}
                  {v.summary.quotes.no?.[0] && <p dir="rtl" className="ar mt-1.5 text-[12.5px] text-faint">«{v.summary.quotes.no[0].text}»</p>}
                </div>
                <div>
                  <div className="flex items-baseline justify-between text-[12px] text-faint"><span>Stated intent <Prov status={v.summary.measures.stated_intent_pct.status} source={v.summary.measures.stated_intent_pct.method} /></span>
                    <span className="num text-[22px] font-semibold text-ink">{v.summary.measures.stated_intent_pct.value}%</span></div>
                  <div className="mt-2"><DecisionBar counts={v.summary.final} /></div>
                </div>
              </li>
            ))}
          </ul>
          <p className="border-t border-line px-5 py-3 text-[11.5px] text-faint">Simulated reactions to the wording only. Use the winner as a candidate for a real ad test, not as a forecast of ad performance.</p>
        </Card>
      )}
    </>
  );
}
