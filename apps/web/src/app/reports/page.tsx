"use client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ExternalLink, FileSpreadsheet, GitBranch, Presentation, Printer } from "lucide-react";
import { Btn, Card, Loading, PageHeader, SimLabel } from "@/components/ui";
import { EvidenceGraph } from "@/components/EvidenceGraph";
import { RunComments } from "@/components/RunComments";
import { useRun, useRunId, useV1Run } from "@/lib/run";
import { api } from "@/lib/api";
import { bestVariant } from "@/lib/derive";
import { useT } from "@/lib/i18n";
import { confKey, type MessageKey } from "@/lib/messages";

const SECTIONS = ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "s10", "s11", "s12", "s13", "s14", "s15"] as const;

export default function ReportsPage() {
  const q = useRun();
  const tr = useT();
  const { runId } = useRunId();
  const [graph, setGraph] = useState(false);
  const [vi, setVi] = useState<number | null>(null);
  const v1 = useV1Run();
  const [exporting, setExporting] = useState<string | null>(null);
  // Excel and PowerPoint are built by the API from the stored v1 run (M1-13): create the report, then download.
  const download = async (format: "xlsx" | "pptx") => {
    if (!v1.data) return;
    setExporting(format);
    try {
      const rep = await api.v1.createReport(v1.data.id);
      window.open(api.v1.reportUrl(rep.id, format), "_blank");
    } catch (e) {
      alert(tr("rep.exportFailed", { msg: (e as Error).message }));
    } finally {
      setExporting(null);
    }
  };
  if (!q.data) return <Loading q={q} />;
  const run = q.data;
  const b = vi ?? bestVariant(run);
  const url = api.reportUrl(runId ?? undefined);
  return (
    <>
      <PageHeader title="Decision Reports"
        sub={tr("rep.sub")}
        right={<SimLabel />} />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-4" title={tr("rep.recommendations")}>
          <div className="rounded-lg border border-[#d2e3fa] bg-brand-soft/50 p-4">
            <div className="text-[12px] font-medium text-brand">{tr("rep.shortlist")}</div>
            <div className="text-lg font-semibold">{run.variants[b].brief.scenario_name}</div>
            <div className="text-sm text-muted">{tr("rep.intentConf", { pct: run.variants[b].summary.measures.stated_intent_pct.value ?? "—", conf: tr(confKey(run.variants[b].summary.confidence.label)) })}</div>
            <Btn className="mt-3" onClick={() => setGraph(true)}><GitBranch size={14} />{tr("rep.why")}</Btn>
          </div>
          <ul className="mt-2">
            {run.recommendations.map((r) => <li key={r} className="flex gap-2.5 border-b border-line py-3 text-[13.5px] leading-relaxed last:border-0"><span aria-hidden className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-faint" /><span dir="auto">{r}</span></li>)}
          </ul>
          <h3 className="mt-4 text-xs font-semibold text-muted">{tr("rep.sections")}</h3>
          <ol className="mt-1 list-decimal ps-5 text-sm">{SECTIONS.map((s) => <li key={s}>{tr(`rep.sec.${s}` as MessageKey)}</li>)}</ol>
        </Card>
        <div className="lg:col-span-4"><RunComments /></div>
        <div className="lg:col-span-8">
          {graph ? (
            <Card title={tr("rep.graph")} right={
              <div className="flex items-center gap-2">
                <select className="h-8 rounded-md border border-line bg-panel px-2 text-[12.5px] shadow-card" value={b} onChange={(e) => setVi(Number(e.target.value))}>
                  {run.variants.map((v, i) => <option key={i} value={i}>{v.brief.scenario_name}</option>)}
                </select>
                <button className="text-xs text-brand" onClick={() => setGraph(false)}>{tr("rep.back")}</button>
              </div>}>
              <EvidenceGraph run={run} vi={b} />
              <p className="mt-2 text-[11px] text-muted">{tr("rep.graphNote")}</p>
            </Card>
          ) : (
            <Card title={tr("rep.report")} right={
              <div className="flex flex-wrap gap-2">
                <a href={url} target="_blank" rel="noreferrer"><Btn variant="ghost"><ExternalLink size={14} />{tr("common.open")}</Btn></a>
                <Btn variant="ghost" disabled={!v1.data || !!exporting} title={v1.data ? tr("rep.xlsxTip") : tr("rep.needsV1")}
                  onClick={() => download("xlsx")}><FileSpreadsheet size={14} />{exporting === "xlsx" ? tr("rep.preparing") : "Excel"}</Btn>
                <Btn variant="ghost" disabled={!v1.data || !!exporting} title={v1.data ? tr("rep.pptxTip") : tr("rep.needsV1")}
                  onClick={() => download("pptx")}><Presentation size={14} />{exporting === "pptx" ? tr("rep.preparing") : "PowerPoint"}</Btn>
                <Btn variant="ghost" onClick={() => { try { (document.getElementById("report") as HTMLIFrameElement).contentWindow!.print(); } catch { window.open(url, "_blank"); } }}><Printer size={14} />{tr("rep.print")}</Btn>
              </div>}>
              {api.isOffline
                ? <p className="p-6 text-sm text-muted">{tr("rep.offline")} <code dir="ltr">uvicorn services.api.app.main:app</code></p>
                : <ReportFrame url={url} />}
            </Card>
          )}
        </div>
      </div>
    </>
  );
}

// The API sends X-Frame-Options: DENY, so the report cannot be framed by URL. Fetch the HTML and show it with srcDoc
// instead (no navigation, so the header does not apply). The report has no scripts; the sandbox keeps it that way.
function ReportFrame({ url }: { url: string }) {
  const tr = useT();
  const q = useQuery({ queryKey: ["report-html", url], queryFn: async () => {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`report ${r.status}`);
    return r.text();
  } });
  if (q.isError) return <p className="p-6 text-[13.5px] text-no">{tr("rep.loadFailed", { msg: String((q.error as Error).message) })}</p>;
  if (!q.data) return <div className="h-[760px] w-full animate-pulse rounded-lg border border-line bg-subtle" aria-label={tr("rep.loading")} />;
  return <iframe id="report" srcDoc={q.data} sandbox="allow-same-origin allow-modals allow-popups" className="h-[760px] w-full rounded-lg border border-line bg-white" title={tr("rep.report")} />;
}
