"use client";
import Link from "next/link";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { FlaskConical, Play, Scale } from "lucide-react";
import { Badge, Btn, Card, PageHeader, SimLabel } from "@/components/ui";
import { api } from "@/lib/api";
import { queryClient, useRunId, useV1Run } from "@/lib/run";
import { useT } from "@/lib/i18n";
import type { MessageKey } from "@/lib/messages";

// Decision Review (M4-14): the Adversarial Consumer Council (blueprint 7.10, API M1-14) and the
// Experiment Optimizer (7.11, API M1-15) for the selected run. Lenses are ways of reading the evidence,
// not measured segments; candidate tests run only after a person approves one.

const SEV = { high: "red", medium: "amber", low: "gray" } as const;

function Empty({ children }: { children: React.ReactNode }) {
  const tr = useT();
  return <Card title={tr("council.notAvailable")}><p className="text-sm text-muted">{children}</p></Card>;
}

export default function CouncilPage() {
  const { runId, setRunId } = useRunId();
  const tr = useT();
  const v1 = useV1Run();
  const rid = v1.data?.id;
  const council = useQuery({ queryKey: ["council", rid], queryFn: () => api.v1.council(rid!), enabled: !!rid });
  const next = useQuery({ queryKey: ["next", rid], queryFn: () => api.v1.nextTest(rid!), enabled: !!rid });
  const [done, setDone] = useState<string | null>(null);
  const approve = useMutation({
    mutationFn: (candidateId: string) => api.v1.approveNextTest(rid!, candidateId),
    onSuccess: async (run) => {
      setDone(tr("council.queued", { id: String(run.id), status: String(run.status ?? "") }));
      await queryClient.invalidateQueries({ queryKey: ["runs"] });
    },
  });

  const header = (
    <PageHeader title="Decision Review"
      sub={tr("council.sub")}
      right={<SimLabel />} />
  );
  if (api.isOffline) return <>{header}<Empty>{tr("council.offline")}</Empty></>;
  if (runId === null) return <>{header}<Empty>{tr("council.noV1Demo")} <Link className="text-brand underline" href="/live/">{tr("council.liveRun")}</Link></Empty></>;
  if (v1.isLoading) return <>{header}<p className="text-sm text-muted">{tr("trust.loading")}</p></>;
  if (!rid) return <>{header}<Empty>{tr("council.legacy")} <Link className="text-brand underline" href="/live/">{tr("council.liveRun")}</Link></Empty></>;

  const c = council.data;
  const n = next.data;
  return (
    <>
      {header}
      <div className="grid gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-8" title={<span className="flex items-center gap-2"><Scale size={16} />{tr("council.council")}</span>}
          sub={c ? <>{tr("council.reviewing")} <span dir="auto">{c.note}</span></> : undefined}>
          {council.isLoading && <p className="text-sm text-muted">{tr("council.reading")}</p>}
          {council.error && <p className="text-sm text-no">{String((council.error as Error).message)}</p>}
          {c && (
            <div className="grid gap-3 md:grid-cols-2">
              {c.lenses.map((l) => (
                <div key={l.lens} className="rounded-lg border border-line p-3">
                  <div className="mb-1.5 flex items-center justify-between gap-2">
                    <span className="text-[13.5px] font-semibold" dir="auto">{l.label}</span>
                    <Badge tone={SEV[l.severity]}>{tr(`council.sev.${l.severity}` as MessageKey)}</Badge>
                  </div>
                  <p className="text-[13px] leading-relaxed" dir="auto">{l.argument}</p>
                  <ul className="mt-2 space-y-0.5 text-[12px] text-muted">
                    {l.evidence.map((e) => <li key={e.fact} dir="auto">{e.fact}: <span className="num font-medium text-ink">{String(e.value)}</span></li>)}
                  </ul>
                  <div className="mt-1.5 text-[11px] text-faint">{tr("council.lensNote", { by: l.worded_by ?? "—" })}</div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <div className="space-y-4 lg:col-span-4">
          {c && <>
            <Card title={tr("council.strongest")}>
              <ul className="space-y-1 text-sm">{c.strongest_objections.map((o) => (
                <li key={o.objection + o.scenario} className="flex justify-between gap-2"><span dir="auto">{o.objection.replaceAll("_", " ")} <span className="text-muted">· {o.scenario}</span></span><span className="num">{o.pct}%</span></li>))}
              </ul>
            </Card>
            {([["council.failure", c.failure_conditions], ["council.contradictory", c.contradictory_evidence],
               ["council.unanswered", c.unanswered_questions], ["council.disproving", c.disproving_experiments]] as const).map(([t, xs]) => (
              <Card key={t} title={tr(t)}><ul className="list-disc space-y-1 ps-4 text-[13px] leading-relaxed">{xs.map((x) => <li key={x} dir="auto">{x}</li>)}</ul></Card>
            ))}
          </>}
        </div>

        <Card className="lg:col-span-12" title={<span className="flex items-center gap-2"><FlaskConical size={16} />{tr("council.nextTest")}</span>}
          sub={n?.note}>
          {next.isLoading && <p className="text-sm text-muted">{tr("council.ranking")}</p>}
          {next.error && <p className="text-sm text-no">{String((next.error as Error).message)}</p>}
          {done && <p className="mb-3 rounded-md bg-brand-soft/60 p-2 text-sm">{done} <button className="text-brand underline" onClick={() => setRunId(null)}>{tr("council.showDemo")}</button></p>}
          {approve.error && <p className="mb-3 text-sm text-no">{String((approve.error as Error).message)}</p>}
          {n && (
            <div className="overflow-x-auto" tabIndex={0}>
            <table className="w-full text-sm">
              <thead><tr className="text-xs text-muted"><th className="text-start">{tr("council.candidate")}</th><th className="text-start">{tr("council.why")}</th><th className="text-start">{tr("council.effect")}</th><th className="text-end">{tr("council.score")}</th><th /></tr></thead>
              <tbody>{n.candidates.map((x) => (
                <tr key={x.id} className="border-t border-line align-top">
                  <td className="py-2 pe-3 font-medium"><span dir="auto">{x.title}</span>{x.id === n.recommended && <Badge tone="blue" className="ms-2">{tr("council.recommended")}</Badge>}</td>
                  <td className="pe-3 text-[13px]" dir="auto">{x.reasoning}</td>
                  <td className="pe-3 text-[13px]"><span dir="auto">{x.expected_effect}</span><div className="text-[11px] text-faint">{x.score_method}</div></td>
                  <td className="num pe-3 text-end">{x.score}</td>
                  <td className="text-end">{x.runnable
                    ? <Btn disabled={approve.isPending} onClick={() => approve.mutate(x.id)}><Play size={13} />{tr("live.approveRun")}</Btn>
                    : <Badge tone="amber">{tr("council.needsReal")}</Badge>}</td>
                </tr>))}
              </tbody>
            </table>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}
