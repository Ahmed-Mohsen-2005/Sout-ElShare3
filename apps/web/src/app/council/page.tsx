"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { FlaskConical, Play, Scale } from "lucide-react";
import { Badge, Btn, Card, PageHeader, SimLabel } from "@/components/ui";
import { api } from "@/lib/api";
import { queryClient, useRunId, useV1Run } from "@/lib/run";

// Decision Review (M4-14): the Adversarial Consumer Council (blueprint 7.10, API M1-14) and the
// Experiment Optimizer (7.11, API M1-15) for the selected run. Lenses are ways of reading the evidence,
// not measured segments; candidate tests run only after a person approves one.

const SEV = { high: "red", medium: "amber", low: "gray" } as const;

function Empty({ children }: { children: React.ReactNode }) {
  return <Card title="Not available for this run"><p className="text-sm text-muted">{children}</p></Card>;
}

export default function CouncilPage() {
  const { runId, setRunId } = useRunId();
  const v1 = useV1Run();
  const rid = v1.data?.id;
  const council = useQuery({ queryKey: ["council", rid], queryFn: () => api.v1.council(rid!), enabled: !!rid });
  const next = useQuery({ queryKey: ["next", rid], queryFn: () => api.v1.nextTest(rid!), enabled: !!rid });
  const [done, setDone] = useState<string | null>(null);
  const approve = useMutation({
    mutationFn: (candidateId: string) => api.v1.approveNextTest(rid!, candidateId),
    onSuccess: async (run) => {
      setDone(`Queued run ${run.id} (${run.status}). It appears in the run picker when it finishes.`);
      await queryClient.invalidateQueries({ queryKey: ["runs"] });
    },
  });

  const header = (
    <PageHeader title="Decision Review"
      sub="Stress-test the strongest option before spending on it: analytical lenses argue against it from the stored evidence, and the optimizer proposes the next most informative test."
      right={<SimLabel />} />
  );
  if (api.isOffline) return <>{header}<Empty>The API is offline. The council and the optimizer read stored runs from the API.</Empty></>;
  if (runId === null) return <>{header}<Empty>The cached demo run has no stored v1 run. Start a study in <a className="text-brand underline" href="/live/">Live Run</a> and pick it in the run picker.</Empty></>;
  if (v1.isLoading) return <>{header}<p className="text-sm text-muted">Loading…</p></>;
  if (!rid) return <>{header}<Empty>This run was made before API v1, so the council and the optimizer cannot read it. Run the study again from <a className="text-brand underline" href="/live/">Live Run</a>.</Empty></>;

  const c = council.data;
  const n = next.data;
  return (
    <>
      {header}
      <div className="grid gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-8" title={<span className="flex items-center gap-2"><Scale size={16} />Adversarial Consumer Council</span>}
          sub={c ? <>Reviewing the scenario with the highest stated intent. {c.note}</> : undefined}>
          {council.isLoading && <p className="text-sm text-muted">The council is reading the run…</p>}
          {council.error && <p className="text-sm text-no">{String((council.error as Error).message)}</p>}
          {c && (
            <div className="grid gap-3 md:grid-cols-2">
              {c.lenses.map((l) => (
                <div key={l.lens} className="rounded-lg border border-line p-3">
                  <div className="mb-1.5 flex items-center justify-between gap-2">
                    <span className="text-[13.5px] font-semibold">{l.label}</span>
                    <Badge tone={SEV[l.severity]}>{l.severity}</Badge>
                  </div>
                  <p className="text-[13px] leading-relaxed">{l.argument}</p>
                  <ul className="mt-2 space-y-0.5 text-[12px] text-muted">
                    {l.evidence.map((e) => <li key={e.fact}>{e.fact}: <span className="num font-medium text-ink">{String(e.value)}</span></li>)}
                  </ul>
                  <div className="mt-1.5 text-[11px] text-faint">lens, not a population segment · worded by {l.worded_by}</div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <div className="space-y-4 lg:col-span-4">
          {c && <>
            <Card title="Strongest objections">
              <ul className="space-y-1 text-sm">{c.strongest_objections.map((o) => (
                <li key={o.objection + o.scenario} className="flex justify-between gap-2"><span>{o.objection.replaceAll("_", " ")} <span className="text-muted">· {o.scenario}</span></span><span className="num">{o.pct}%</span></li>))}
              </ul>
            </Card>
            {([["Failure conditions", c.failure_conditions], ["Contradictory evidence", c.contradictory_evidence],
               ["Questions the business has not answered", c.unanswered_questions], ["Experiments that could disprove it", c.disproving_experiments]] as const).map(([t, xs]) => (
              <Card key={t} title={t}><ul className="list-disc space-y-1 ps-4 text-[13px] leading-relaxed">{xs.map((x) => <li key={x}>{x}</li>)}</ul></Card>
            ))}
          </>}
        </div>

        <Card className="lg:col-span-12" title={<span className="flex items-center gap-2"><FlaskConical size={16} />Next test (Experiment Optimizer)</span>}
          sub={n?.note}>
          {next.isLoading && <p className="text-sm text-muted">Ranking candidate tests…</p>}
          {next.error && <p className="text-sm text-no">{String((next.error as Error).message)}</p>}
          {done && <p className="mb-3 rounded-md bg-brand-soft/60 p-2 text-sm">{done} <button className="text-brand underline" onClick={() => setRunId(null)}>Show the demo run</button></p>}
          {approve.error && <p className="mb-3 text-sm text-no">{String((approve.error as Error).message)}</p>}
          {n && (
            <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-xs text-muted"><th className="text-start">Candidate</th><th className="text-start">Why</th><th className="text-start">Expected effect</th><th className="text-end">Score</th><th /></tr></thead>
              <tbody>{n.candidates.map((x) => (
                <tr key={x.id} className="border-t border-line align-top">
                  <td className="py-2 pe-3 font-medium">{x.title}{x.id === n.recommended && <Badge tone="blue" className="ms-2">recommended</Badge>}</td>
                  <td className="pe-3 text-[13px]">{x.reasoning}</td>
                  <td className="pe-3 text-[13px]">{x.expected_effect}<div className="text-[11px] text-faint">{x.score_method}</div></td>
                  <td className="num pe-3 text-end">{x.score}</td>
                  <td className="text-end">{x.runnable
                    ? <Btn disabled={approve.isPending} onClick={() => approve.mutate(x.id)}><Play size={13} />Approve and run</Btn>
                    : <Badge tone="amber">needs real-world data</Badge>}</td>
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
