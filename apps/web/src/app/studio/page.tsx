"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Plus, Sparkles, Trash2, Play } from "lucide-react";
import type { ScenarioInput, StudyInput, V1 } from "@ses/api-client";
import { Badge, Btn, Card, PageHeader, Prov } from "@/components/ui";
import { api, useApiStatus } from "@/lib/api";
import { useLang, useT } from "@/lib/i18n";
import { selectFinishedRun, useMeta, useRunId } from "@/lib/run";
import { fmtNum } from "@/lib/format";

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
  const [v1brief, setV1brief] = useState<V1.StudyBrief | null>(null);  // brief agent v2: gaps, contradictions, guardrails
  // Draft v1 study made on extraction, so the study designer can propose hypotheses before the run; the run reuses it.
  const [draftId, setDraftId] = useState<string | null>(null);
  const [proposal, setProposal] = useState<V1.DesignProposal | null>(null);
  const [proposalError, setProposalError] = useState("");
  const [editedSinceProposal, setEditedSinceProposal] = useState(false);
  const set = <K extends keyof StudyInput>(k: K, v: StudyInput[K]) => { setF((x) => ({ ...x, [k]: v })); setApproved(false); setEditedSinceProposal(true); };
  const setSc = (i: number, patch: Partial<ScenarioInput>) => set("scenarios", f.scenarios.map((s, j) => (j === i ? { ...s, ...patch } : s)));
  // Without an LLM on the server, an "llm" choice falls back to rules. Adjusted while rendering (no effect, no stale
  // form); other fields and the approval stay as they are.
  if (meta.data && !meta.data.llm_available && f.engine === "llm") setF((x) => ({ ...x, engine: "rules" }));

  const { lang } = useLang();
  const tr = useT();
  const apiStatus = useApiStatus();
  const offline = apiStatus === "offline";
  const waking = apiStatus === "waking";
  const waitTip = waking ? tr("warm.waitingTip") : undefined;
  const llm = f.engine === "llm" || (f.engine === "auto" && !!meta.data?.llm_available);
  const repeats = f.repeats || (llm ? 1 : 3);
  const calls = llm ? f.n * f.scenarios.length * (f.rounds + 1) * repeats : 0;
  const flagged = !!v1brief?.guardrail?.requires_human_review;
  const missing = [
    ...(v1brief?.missing_information ?? []).map((m) => tr("studio.miss.blocking", { m })),
    ...(v1brief?.contradictions ?? []).map((c) => tr("studio.miss.contradiction", { c })),
    ...(v1brief?.guardrail?.findings ?? []).map((g) => tr("studio.miss.flagged", { r: g.reason })),
    !f.business_question && tr("studio.miss.question"),
    f.reference_price == null && tr("studio.miss.refPrice"),
    !meta.data?.message_scoring && f.scenarios.some((s) => s.message) && tr("studio.miss.message"),
    f.n < 100 && tr("studio.miss.small", { n: f.n }),
    f.scenarios.length < 2 && tr("studio.miss.alternative"),
  ].filter(Boolean) as string[];

  const parse = async () => {
    setBusy(tr("studio.busyBrief")); setMsg("");
    try {
      // Brief agent v2 (API v1): responsible-use screen first, then extraction with gaps and contradictions.
      const { brief: b } = await api.v1.brief(brief);
      setV1brief(b);
      const prices = [...new Set([b.price_range?.min, b.price_range?.max].filter((x): x is number => x != null))];
      setF((x) => ({
        ...x, product: b.product_service || x.product, business_question: b.primary_decision || b.business_problem,
        category: b.category, governorate: b.geographic_scope ?? x.governorate, unit: b.price_range?.unit ?? x.unit, notes: b.business_problem,
        scenarios: prices.length
          ? prices.map((p, i) => ({ name: `${i ? "Alternative" : "Baseline"}: ${p} EGP`, price: p, discount_pct: 0, channel: null, message: "" }))
          : x.scenarios,
      }));
      setMsg(b.parsed_by === "llm" ? tr("studio.extractedLlm") : tr("studio.extractedRules"));
      await draftAndPropose(b);
    } catch (e) { setV1brief(null); setMsg(String(e)); }
    setBusy(""); setApproved(false);
  };
  // Replace any earlier draft, then ask the study designer for research questions and hypotheses (proposals only).
  const draftAndPropose = async (b: V1.StudyBrief) => {
    setProposal(null); setProposalError(""); setEditedSinceProposal(false);
    if (draftId) {
      try { await api.v1.deleteStudy(draftId); } catch (e) { if (process.env.NODE_ENV === "development") console.warn("draft delete failed", e); }
      setDraftId(null);
    }
    try {
      const question = b.primary_decision || b.business_problem || brief.slice(0, 200);
      const st = await api.v1.createStudy({ title: b.product_service || "Untitled study", business_problem: b.business_problem || question,
        objective: question || "Compare the alternatives", brief: b });
      setDraftId(st.id);
      setBusy(tr("studio.busyDesigner"));
      setProposal(await api.v1.proposeDesign(st.id, f.engine));
    } catch (e) { setProposalError(e instanceof Error ? e.message : String(e)); }
  };
  const run = async () => {
    setBusy(tr("studio.busyRun", { n: f.n, k: f.scenarios.length, r: f.rounds })); setMsg("");
    try {
      // A v1 study, step by step: study + brief, audience, scenarios, the designer's plan with this sample size,
      // a person's approval, then the run (so the council, next test and exports can read it).
      const st = draftId ? { id: draftId } : await api.v1.createStudy({ title: f.product, business_problem: f.business_question || f.product,
        objective: f.business_question || "Compare the alternatives", brief: v1brief ?? undefined });
      // The draft is used once: a retry after a failed run starts a fresh study, so scenarios are never added twice.
      if (draftId) setDraftId(null);
      await api.v1.setAudience(st.id, { filters: { governorate: f.governorate, area: f.area }, target_sample_size: f.n });
      for (const sc of f.scenarios) {
        await api.v1.addScenario(st.id, { name: sc.name, offer: {
          product: f.product, category: f.category, unit: f.unit, purchases_per_month: f.purchases_per_month, notes: f.notes,
          channel: sc.channel ?? f.channel, reference_price: f.reference_price,
          message: sc.message, discount_pct: sc.discount_pct, price: sc.price, list_price: sc.discount_pct ? sc.price : null } });
      }
      const prop = await api.v1.proposeDesign(st.id, f.engine);
      await api.v1.setDesign(st.id, { ...prop.design, proposed_sample_size: f.n, rounds: f.rounds,
        sample_size_rationale: f.n === prop.design.proposed_sample_size ? prop.design.sample_size_rationale
          : `${f.n} agents chosen in Research Studio (the designer proposed ${prop.design.proposed_sample_size}: ${prop.design.sample_size_rationale})` });
      await api.v1.approve(st.id, { review_acknowledged: flagged });
      let run = await api.v1.createRun(st.id, { engine: f.engine, rounds: f.rounds, repeats: f.repeats, seed: f.seed });
      while (run.status === "queued" || run.status === "running") {
        await new Promise((res) => setTimeout(res, 1000));
        run = await api.v1.run(run.id);
      }
      if (run.status !== "completed") throw new Error(`Run ${run.status}: ${run.error?.message ?? ""}`);
      await selectFinishedRun(run.id, setRunId);
      router.push("/simulation/");
    } catch (e) { setMsg(String(e)); }
    setBusy("");
  };

  return (
    <>
      <PageHeader title="Research Studio" sub={tr("studio.sub")} />
      {offline && <div className="mb-4 border-s-2 border-accent bg-panel p-3 text-sm">{tr("studio.offline")} <code dir="ltr">uvicorn services.api.app.main:app --port 8000</code></div>}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-6 lg:col-span-8">
          <Card title={tr("studio.c1")}>
            <textarea dir="auto" aria-label={tr("studio.c1")} className={`${inp} ar h-24`} value={brief} onChange={(e) => setBrief(e.target.value)} />
            <div className="mt-2 flex items-center gap-3">
              <Btn onClick={parse} disabled={!!busy || offline || waking} title={waitTip}><Sparkles size={14} />{tr("studio.extract")}</Btn>
              {msg && <span className="text-xs text-muted">{msg}</span>}
            </div>
          </Card>
          <Card title={tr("studio.c2")}>
            <div className="grid gap-4 md:grid-cols-3">
              <Field label={tr("studio.f.product")}><input className={inp} dir="auto" value={f.product} onChange={(e) => set("product", e.target.value)} /></Field>
              <div className="md:col-span-2"><Field label={tr("studio.f.question")}><input className={inp} dir="auto" value={f.business_question} onChange={(e) => set("business_question", e.target.value)} /></Field></div>
              <Field label={tr("studio.f.category")}>
                <select className={inp} value={f.category} onChange={(e) => set("category", e.target.value)}>
                  {meta.data?.categories.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
                </select></Field>
              <Field label={tr("studio.f.unit")}>
                <select className={inp} value={f.unit} onChange={(e) => set("unit", e.target.value as StudyInput["unit"])}>
                  {meta.data?.units.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
                </select></Field>
              <Field label={tr("studio.f.ppm")} status="assumption"><input type="number" className={inp} value={f.purchases_per_month} onChange={(e) => set("purchases_per_month", Number(e.target.value))} /></Field>
              <Field label={tr("studio.f.channel")}>
                <select className={inp} value={f.channel} onChange={(e) => set("channel", e.target.value as StudyInput["channel"])}>
                  {meta.data?.channels.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
                </select></Field>
              <Field label={tr("studio.f.refPrice")}><input type="number" className={inp} value={f.reference_price ?? ""} placeholder={tr("scen.notStated")} onChange={(e) => set("reference_price", e.target.value === "" ? null : Number(e.target.value))} /></Field>
              <Field label={tr("bi.purchaseRate")} status="assumption"><input type="number" step={0.05} className={inp} value={f.conversion_rate} onChange={(e) => set("conversion_rate", Number(e.target.value))} /></Field>
            </div>
          </Card>
          <Card title={tr("studio.c3")}>
            <div className="grid gap-4 md:grid-cols-4">
              <Field label={tr("studio.f.governorate")}>
                <select className={inp} value={f.governorate} onChange={(e) => set("governorate", e.target.value)}>
                  {meta.data?.governorates.map((g) => <option key={g.key} value={g.key}>{g.name}</option>)}
                </select></Field>
              <Field label={tr("studio.f.area")}>
                <select className={inp} value={f.area} onChange={(e) => set("area", e.target.value as StudyInput["area"])}>
                  <option value="mix">{tr("studio.area.mix")}</option><option value="urban">{tr("studio.area.urban")}</option><option value="rural">{tr("studio.area.rural")}</option>
                </select></Field>
              <Field label={tr("studio.f.agents", { max: meta.data?.max_agents ?? 1000 })}><input type="number" className={inp} value={f.n} onChange={(e) => set("n", Number(e.target.value))} /></Field>
              <Field label={tr("scen.rounds")}><input type="number" min={0} max={5} className={inp} value={f.rounds} onChange={(e) => set("rounds", Number(e.target.value))} /></Field>
              <Field label={tr("live.engine")}>
                <select className={inp} value={f.engine} onChange={(e) => set("engine", e.target.value as StudyInput["engine"])}>
                  <option value="auto">{tr("studio.eng.auto")}</option><option value="rules">{tr("studio.eng.rules")}</option>
                  <option value="llm" disabled={!meta.data?.llm_available}>{meta.data?.llm_available ? tr("studio.eng.llm") : tr("studio.eng.llmNoKey")}</option>
                </select></Field>
              <Field label={tr("studio.f.seed")}><input type="number" className={inp} value={f.seed} onChange={(e) => set("seed", Number(e.target.value))} /></Field>
            </div>
            <p className="mt-2 text-[11px] text-muted">{tr("studio.sampling")}</p>
          </Card>
          <Card title={tr("studio.c4")} right={<Btn variant="ghost" disabled={f.scenarios.length >= 6} onClick={() => set("scenarios", [...f.scenarios, { name: `Alternative ${f.scenarios.length}`, price: f.scenarios[0]?.price ?? 10, discount_pct: 0, channel: null, message: "" }])}><Plus size={14} />{tr("studio.add")}</Btn>}>
            <div className="overflow-x-auto" tabIndex={0}>
            <table className="w-full text-sm">
              <thead><tr className="text-xs text-muted"><th className="text-start">{tr("studio.th.name")}</th><th className="text-start">{tr("studio.th.price")}</th><th className="text-start">{tr("studio.th.discount")}</th><th className="text-start">{tr("studio.f.channel")}</th><th className="text-start">{tr("scen.adMessage")}</th><th /></tr></thead>
              <tbody>{f.scenarios.map((s, i) => (
                <tr key={i} className="border-t border-line">
                  <td className="py-1.5 pe-2"><input dir="auto" aria-label={`${tr("studio.th.name")} ${i + 1}`} className={inp} value={s.name} onChange={(e) => setSc(i, { name: e.target.value })} />{i === 0 && <span className="text-[10px] text-muted">{tr("common.baseline")}</span>}</td>
                  <td className="pe-2"><input type="number" aria-label={`${tr("studio.th.price")} ${i + 1}`} className={`${inp} w-20`} value={s.price} onChange={(e) => setSc(i, { price: Number(e.target.value) })} /></td>
                  <td className="pe-2"><input type="number" aria-label={`${tr("studio.th.discount")} ${i + 1}`} className={`${inp} w-16`} value={s.discount_pct ?? 0} onChange={(e) => setSc(i, { discount_pct: Number(e.target.value) })} /></td>
                  <td className="pe-2"><select aria-label={`${tr("studio.f.channel")} ${i + 1}`} className={inp} value={s.channel ?? ""} onChange={(e) => setSc(i, { channel: (e.target.value || null) as ScenarioInput["channel"] })}>
                    <option value="">{tr("studio.sameAsStudy")}</option>{meta.data?.channels.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select></td>
                  <td className="pe-2"><input dir="auto" aria-label={`${tr("scen.adMessage")} ${i + 1}`} className={inp} value={s.message ?? ""} onChange={(e) => setSc(i, { message: e.target.value })} /></td>
                  <td>{i > 0 && <button aria-label={tr("studio.remove")} onClick={() => set("scenarios", f.scenarios.filter((_, j) => j !== i))}><Trash2 size={14} className="text-muted" /></button>}</td>
                </tr>))}
              </tbody>
            </table>
            </div>
          </Card>
        </div>
        <div className="space-y-6 lg:col-span-4">
          <Card title={tr("live.hypotheses")}>
            {offline ? <p className="text-sm text-muted">{tr("studio.hypOffline")}</p>
              : proposal ? (
                <div className="space-y-3 text-sm">
                  {proposal.design.research_questions.length > 0 && (
                    <div>
                      <div className="mb-1 text-[12px] font-medium text-muted">{tr("live.questions")}</div>
                      <ul className="space-y-1.5">{proposal.design.research_questions.map((q) => <li key={q} className="flex items-start gap-2"><Badge tone="gray">{tr("live.proposed")}</Badge><span dir="auto">{q}</span></li>)}</ul>
                    </div>)}
                  <div>
                    <div className="mb-1 text-[12px] font-medium text-muted">{tr("live.hypotheses")}</div>
                    {proposal.design.hypotheses.length
                      ? <ul className="space-y-1.5">{proposal.design.hypotheses.map((h) => <li key={h.text} className="flex items-start gap-2"><Badge tone="gray">{tr("live.proposed")}</Badge><span dir="auto">{h.text}</span></li>)}</ul>
                      : <p className="text-muted">{tr("studio.noHyp")}</p>}
                  </div>
                  {(proposal.warnings ?? []).length > 0 && <ul className="list-disc ps-5 text-[12px] text-accent">{proposal.warnings!.map((w) => <li key={w} dir="auto">{w}</li>)}</ul>}
                  <p className="text-[11px] text-muted">{tr("studio.proposalsNote")}{editedSinceProposal && ` ${tr("studio.reExtract")}`}</p>
                </div>)
              : proposalError ? <p className="text-sm text-no">{tr("studio.proposalError", { e: proposalError })}</p>
              : <p className="text-sm text-muted">{tr("studio.extractFirst")}</p>}
          </Card>
          {meta.data?.message_scoring && f.scenarios.some((s) => s.message) && (
            <p className="-mt-3 text-[12px] text-muted">{tr("studio.msgScored")}</p>)}
          <Card title={tr("studio.missingTitle")}>
            {missing.length ? <ul className="list-disc space-y-1 ps-5 text-sm">{missing.map((m) => <li key={m} dir="auto">{m}</li>)}</ul> : <p className="text-sm text-yes">{tr("studio.nothingMissing")}</p>}
          </Card>
          <Card title={tr("studio.costTitle")}>
            <dl className="grid grid-cols-2 gap-y-1 text-sm">
              <dt className="text-muted">{tr("live.engine")}</dt><dd>{llm ? `LLM (${meta.data?.model})` : tr("studio.eng.rules")}</dd>
              <dt className="text-muted">{tr("studio.reactions")}</dt><dd className="tabular-nums">{fmtNum(f.n * f.scenarios.length * (f.rounds + 1) * repeats, lang)}</dd>
              <dt className="text-muted">{tr("studio.llmCalls")}</dt><dd className="tabular-nums">{fmtNum(calls, lang)}</dd>
              <dt className="text-muted">{tr("studio.repeats")}</dt><dd>{repeats}</dd>
            </dl>
            <p className="mt-2 text-[11px] text-muted">{tr("studio.costNote")}</p>
          </Card>
          <Card title={tr("studio.c5")}>
            <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={approved} onChange={(e) => setApproved(e.target.checked)} />
              {tr("studio.checked")}{flagged && ` ${tr("studio.flaggedReviewed")}`}</label>
            <Btn className="mt-3 w-full justify-center" disabled={!approved || !!busy || offline || waking || f.scenarios.length < 1} title={waitTip} onClick={run}><Play size={14} />{tr("studio.runStudy")}</Btn>
            {busy && <p className="mt-2 text-xs text-brand">{busy}</p>}
          </Card>
        </div>
      </div>
    </>
  );
}
