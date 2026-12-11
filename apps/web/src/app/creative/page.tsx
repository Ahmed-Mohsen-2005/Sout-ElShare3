"use client";
import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ImagePlus, Loader2, Plus, RotateCw, Sparkles, Trash2 } from "lucide-react";
import { ApiError, type CreativeCompareRequest, type CreativeInput, type CreativeJob } from "@ses/api-client";
import { Badge, Btn, Card, Loading, PageHeader, SimLabel } from "@/components/ui";
import { CreativeCard } from "@/components/creative/CreativeCard";
import { SegmentTable } from "@/components/creative/SegmentTable";
import { api, useApiStatus } from "@/lib/api";
import { useMeta } from "@/lib/run";
import { readPrefs } from "@/lib/prefs";
import { t, useLang } from "@/lib/i18n";

const inp = "w-full min-w-0 rounded-md border border-line bg-panel px-3 py-2 text-[13.5px] shadow-card outline-none hover:border-line-strong focus:border-brand focus:ring-3 focus:ring-brand/15";

const IMAGE_TYPES = ["image/png", "image/jpeg", "image/webp"];
const IMAGE_MAX = 5 * 1024 * 1024;
const POLL_LIMIT_MS = 5 * 60 * 1000;

type Draft = CreativeInput & { preview?: string; uploading?: boolean; uploadError?: string };

const START: Draft[] = [
  { name: "Message A", message: "اطلب بقالتك من الموبايل وتوصلك لحد البيت في ساعة." },
  { name: "Message B", message: "توصيل البقالة بـ 5 جنيه بس، أرخص من المواصلات." },
];

const terminal = (s?: CreativeJob["status"]) => s === "completed" || s === "failed";

// Message testing on one simulated audience (blueprint 7.6): each message runs as a scenario on the same households
// and random draws, so only the wording differs. A fixed rubric scores the wording (an assumption); stated intent comes
// from the behaviour model. An LLM, when used, only adds observations and never changes a score.
export default function Creative() {
  const meta = useMeta();
  const status = useApiStatus();
  const { lang } = useLang();
  const [product, setProduct] = useState("تطبيق توصيل بقالة");
  const [category, setCategory] = useState("food");
  const [gov, setGov] = useState("dakahlia");
  const [area, setArea] = useState("mix");
  const [price, setPrice] = useState(10);
  const [n, setN] = useState(50);
  const [exposures, setExposures] = useState(1);
  const [engine, setEngine] = useState<"rules" | "llm">("rules");
  const [items, setItems] = useState<Draft[]>(START);
  const [submitting, setSubmitting] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [inputs, setInputs] = useState<CreativeInput[]>([]);
  const [showFatigue, setShowFatigue] = useState(false);
  const pollStart = useRef(0);
  const [timedOut, setTimedOut] = useState(false);

  const job = useQuery({
    queryKey: ["creative", jobId],
    queryFn: () => api.v1.creativeCompareJob(jobId!),
    enabled: !!jobId && !timedOut,
    retry: false,
    refetchInterval: (q) => {
      if (terminal(q.state.data?.status) || q.state.error) return false;
      if (pollStart.current && Date.now() - pollStart.current > POLL_LIMIT_MS) { setTimeout(() => setTimedOut(true)); return false; }
      return Math.min(5000, 1000 * 1.5 ** q.state.dataUpdateCount);  // 1 s, backing off to 5 s
    },
  });
  useEffect(() => () => { items.forEach((x) => x.preview && URL.revokeObjectURL(x.preview)); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  if (!meta.data) return <Loading q={meta} />;
  const m = meta.data;
  const mock = api.creativeMock;
  const available = mock || (status === "online" && !!m.creative_available);
  const maxCreatives = Math.min(6, m.public_demo ? m.public_demo_limits?.max_creatives ?? 4 : 6);
  const maxN = m.public_demo ? Math.min(m.max_agents, m.public_demo_limits?.max_n ?? m.max_agents) : m.max_agents;
  const llmOk = (m.creative_engines ?? []).includes("llm");

  const messages = items.map((x) => x.message.trim());
  const blocker = items.length < 2 ? "Add at least two messages."
    : messages.some((x) => !x) ? "Every message needs text."
    : new Set(messages).size < messages.length ? "Two messages are the same."
    : items.some((x) => !x.name.trim()) ? "Every message needs a name."
    : items.some((x) => x.uploading) ? "An image is still uploading."
    : n < 10 || n > maxN ? `Households must be between 10 and ${maxN}.`
    : null;
  const running = submitting || (!!jobId && !timedOut && !terminal(job.data?.status) && !job.error);

  const setItem = (i: number, patch: Partial<Draft>) => setItems((xs) => xs.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  async function pickImage(i: number, file: File | undefined) {
    if (!file) return;
    if (!IMAGE_TYPES.includes(file.type)) { setItem(i, { uploadError: "Use a PNG, JPEG or WebP image." }); return; }
    if (file.size > IMAGE_MAX) { setItem(i, { uploadError: "The image is larger than 5 MB." }); return; }
    const preview = URL.createObjectURL(file);
    setItem(i, { preview, uploading: true, uploadError: undefined, image_upload_id: undefined });
    try {
      const up = await api.v1.upload(file);
      setItem(i, { uploading: false, image_upload_id: up.id });
    } catch (e) {
      setItem(i, { uploading: false, uploadError: e instanceof Error ? e.message : String(e) });
    }
  }

  async function go() {
    setSubmitting(true); setErr(null); setTimedOut(false);
    const creatives: CreativeInput[] = items.map((x, i) => ({
      id: `C${i + 1}`, name: x.name.trim(), message: x.message.trim(),
      ...(x.slogan?.trim() ? { slogan: x.slogan.trim() } : {}),
      ...(x.brand_name?.trim() ? { brand_name: x.brand_name.trim() } : {}),
      ...(x.product_description?.trim() ? { product_description: x.product_description.trim() } : {}),
      ...(x.image_upload_id ? { image_upload_id: x.image_upload_id } : {}),
    }));
    const body: CreativeCompareRequest = {
      offer: { product, category, price, unit: "per_purchase", purchases_per_month: 4, channel: "delivery", discount_pct: 0, message: "", notes: "" },
      audience: { governorate: gov, area }, sample_size: n, creatives, engine, rounds: 2, repeats: 2, exposures, seed: readPrefs().seed, study_id: null,
    };
    try {
      const j = await api.v1.creativeCompare(body);
      setInputs(creatives);
      pollStart.current = Date.now();
      setJobId(j.id);
    } catch (e) {
      setErr(e instanceof ApiError ? `${e.message}${e.status ? ` (${e.status})` : ""}` : String(e));
    } finally { setSubmitting(false); }
  }

  const result = job.data?.status === "completed" ? job.data.result : null;
  const lost = job.error instanceof ApiError && job.error.status === 404;
  const rubric = typeof result?.versions?.creative_rubric === "string" ? result.versions.creative_rubric : undefined;
  const ranked = result ? [...result.creatives].sort((a, b) => a.rank - b.rank) : [];

  return (
    <>
      <PageHeader title={t(lang, "Creative Studio", "استوديو الإعلانات")}
        sub="Compare ad messages on the same simulated audience. Price, households and seed stay fixed, so only the wording changes."
        right={<SimLabel />} />

      {!available && (
        <div className="mb-6 rounded-lg border border-[#fde2bf] bg-[#fff4e5] p-4 text-[13.5px] text-accent">
          {status === "offline" ? "Message testing needs the API."
            : status === "online" ? "Message testing is not available on this server."
            : "Checking whether this server offers message testing…"}
        </div>
      )}
      {mock && <div className="mb-6 rounded-lg border border-line bg-subtle p-3 text-[12.5px] text-muted">Development mode: results come from a bundled sample comparison of two fixed messages (simulated, computed earlier), not from your inputs or this server.</div>}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Card title="Messages" sub={`Egyptian Arabic or English, 2 to ${maxCreatives} variants. The first is the baseline.`}>
          <ol className="space-y-4">
            {items.map((x, i) => (
              <li key={i} className="flex items-start gap-3">
                <span className="mt-2 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-subtle text-[12px] font-semibold text-muted ring-1 ring-line">{i + 1}</span>
                <div className="min-w-0 flex-1 space-y-2">
                  <input className={inp} value={x.name} maxLength={80} onChange={(e) => setItem(i, { name: e.target.value })} aria-label={`Name of message ${i + 1}`} />
                  <textarea dir="auto" rows={2} maxLength={2000} value={x.message} onChange={(e) => setItem(i, { message: e.target.value })} className={`ar ${inp}`} aria-label={`Message ${i + 1}`} />
                  <details className="text-[12.5px]">
                    <summary className="cursor-pointer text-muted hover:text-ink">Slogan, brand, description, image (optional)</summary>
                    <div className="mt-2 grid gap-2 sm:grid-cols-2">
                      <input dir="auto" className={inp} placeholder="Slogan" maxLength={200} value={x.slogan ?? ""} onChange={(e) => setItem(i, { slogan: e.target.value })} aria-label={`Slogan ${i + 1}`} />
                      <input dir="auto" className={inp} placeholder="Brand name" maxLength={80} value={x.brand_name ?? ""} onChange={(e) => setItem(i, { brand_name: e.target.value })} aria-label={`Brand name ${i + 1}`} />
                      <textarea dir="auto" rows={2} className={`${inp} sm:col-span-2`} placeholder="Product description" maxLength={500} value={x.product_description ?? ""}
                        onChange={(e) => setItem(i, { product_description: e.target.value })} aria-label={`Product description ${i + 1}`} />
                      <label className="flex cursor-pointer items-center gap-2 text-muted sm:col-span-2">
                        <ImagePlus size={14} aria-hidden /> <span>Image (PNG, JPEG or WebP, up to 5 MB)</span>
                        <input type="file" accept={IMAGE_TYPES.join(",")} className="sr-only" disabled={!available || mock} onChange={(e) => pickImage(i, e.target.files?.[0])} />
                      </label>
                      {x.preview && (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={x.preview} alt={`Image for message ${i + 1}`} className="h-20 w-auto rounded-md border border-line object-contain" />
                      )}
                      {x.uploading && <span className="text-muted">Uploading…</span>}
                      {x.uploadError && <span className="text-no sm:col-span-2">{x.uploadError}</span>}
                    </div>
                  </details>
                </div>
                <button aria-label={`Remove message ${i + 1}`} disabled={items.length <= 2} onClick={() => setItems(items.filter((_, j) => j !== i))}
                  className="mt-1.5 grid h-8 w-8 shrink-0 place-items-center rounded-md text-faint hover:bg-subtle hover:text-no disabled:opacity-30"><Trash2 size={14} /></button>
              </li>
            ))}
          </ol>
          <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-line pt-4">
            <Btn variant="ghost" onClick={() => setItems([...items, { name: `Message ${String.fromCharCode(65 + items.length)}`, message: "" }])} disabled={items.length >= maxCreatives}><Plus size={14} /> Add message</Btn>
            <Btn onClick={go} disabled={!available || running || !!blocker} title={blocker ?? undefined}>
              {running ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />} Test messages</Btn>
            {available && blocker && <span className="text-[12.5px] text-muted">{blocker}</span>}
            {running && <span className="text-[12.5px] text-muted">{job.data?.status === "running" ? "Simulating households…" : "Queued…"}</span>}
            {err && <span className="text-[13px] text-no">{err}</span>}
          </div>
        </Card>

        <Card title="Audience and offer">
          <div className="space-y-4 text-[13px]">
            <label className="block"><span className="mb-1.5 block font-medium">Product</span><input dir="auto" className={`ar ${inp}`} value={product} onChange={(e) => setProduct(e.target.value)} /></label>
            <label className="block"><span className="mb-1.5 block font-medium">Category</span>
              <select className={inp} value={category} onChange={(e) => setCategory(e.target.value)}>{m.categories.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select></label>
            <div className="grid grid-cols-2 gap-3">
              <label className="block"><span className="mb-1.5 block font-medium">Governorate</span>
                <select className={inp} value={gov} onChange={(e) => setGov(e.target.value)}>{m.governorates.map((g) => <option key={g.key} value={g.key}>{lang === "ar" ? g.name_ar : g.name}</option>)}</select></label>
              <label className="block"><span className="mb-1.5 block font-medium">Area</span>
                <select className={inp} value={area} onChange={(e) => setArea(e.target.value)}>
                  <option value="mix">Urban + rural</option><option value="urban">Urban</option><option value="rural">Rural</option></select></label>
              <label className="block"><span className="mb-1.5 block font-medium">Price (EGP)</span><input type="number" min={0} className={inp} value={price} onChange={(e) => setPrice(Number(e.target.value))} /></label>
              <label className="block"><span className="mb-1.5 block font-medium">Households</span><input type="number" min={10} max={maxN} className={inp} value={n} onChange={(e) => setN(Number(e.target.value))} /></label>
              <label className="block"><span className="mb-1.5 block font-medium">Exposures</span><input type="number" min={1} max={8} className={inp} value={exposures} onChange={(e) => setExposures(Math.max(1, Math.min(8, Number(e.target.value))))} /></label>
              <label className="block"><span className="mb-1.5 block font-medium">Engine</span>
                <select className={inp} value={engine} onChange={(e) => setEngine(e.target.value as "rules" | "llm")}>
                  <option value="rules">Rules</option>
                  {llmOk && <option value="llm">LLM</option>}
                </select></label>
            </div>
            {engine === "llm" && <p className="text-[11.5px] text-muted">LLM writes observations only; scores come from the rubric.</p>}
          </div>
        </Card>
      </div>

      {timedOut && (
        <div className="mt-6 flex items-center gap-3 rounded-lg border border-line bg-panel p-4 text-[13px]">
          The comparison is still running. <Btn variant="ghost" onClick={() => { pollStart.current = Date.now(); setTimedOut(false); }}><RotateCw size={14} /> Check again</Btn>
        </div>
      )}
      {lost && <p className="mt-6 text-[13px] text-no">The comparison was lost (the server may have restarted); run it again.</p>}
      {job.error && !lost && <p className="mt-6 text-[13px] text-no">Could not read the comparison: {(job.error as Error).message}</p>}
      {job.data?.status === "failed" && (
        <div className="mt-6 flex items-center gap-3 text-[13px] text-no">
          The comparison failed: {job.data.error?.message ?? "unknown error"}
          {job.data.error?.retryable && <Btn variant="ghost" onClick={go}><RotateCw size={14} /> Try again</Btn>}
        </div>
      )}

      {result && (
        <>
          <Card className="mt-6" flush title="Results"
            sub={`${result.sample_size ?? n} simulated households · seed ${result.seed ?? "—"} · ${job.data?.engine_used ?? "rules"} engine · ${result.exposures} exposure${result.exposures === 1 ? "" : "s"}`}
            right={<div className="flex items-center gap-2">
              {result.clear_difference ? <Badge tone="green">clear difference</Badge> : <Badge tone="amber">no clear difference</Badge>}
              <SimLabel />
            </div>}>
            <p className="border-b border-line px-5 py-3 text-[13.5px]" dir="auto">{result.summary}</p>
            <ul className="divide-y divide-line">
              {ranked.map((row) => (
                <CreativeCard key={row.creative_id} row={row} input={job.data?.request.creatives.find((x) => x.id === row.creative_id) ?? inputs.find((x) => x.id === row.creative_id)}
                  best={row.creative_id === result.best} rubric={rubric} showFatigue={showFatigue || result.exposures > 1} />
              ))}
            </ul>
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-3 text-[11.5px] text-faint">
              <span>Method: {result.method}</span>
              {result.exposures <= 1 && <button className="text-muted underline hover:text-ink" onClick={() => setShowFatigue((x) => !x)}>{showFatigue ? "Hide" : "Show"} wear-out by exposure</button>}
            </div>
          </Card>

          <Card className="mt-6" title="Segment reactions" sub="Stated intent and comprehension by segment, same households for every message">
            <SegmentTable rows={ranked} />
          </Card>

          <div className="mt-4 rounded-lg border border-line bg-subtle p-4 text-[12px] text-muted">
            <div className="mb-1 font-medium text-ink">Limitations</div>
            <ul className="list-disc space-y-0.5 ps-5">{result.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
            <p className="mt-2">Simulated reactions to the wording, not a measured audience. Use the leading message as a candidate for a real ad test, not as a forecast of ad performance.</p>
          </div>
        </>
      )}
    </>
  );
}
