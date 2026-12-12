"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { CheckCircle2, Link2, MessageSquare } from "lucide-react";
import { Btn, Card } from "@/components/ui";
import { api } from "@/lib/api";
import { useLang, useT } from "@/lib/i18n";
import { fmtDate } from "@/lib/format";
import { queryClient, useV1Run } from "@/lib/run";

// Collaboration (M4-16 on the M1-21 API): comments on the selected run and a read-only share link to its report.
export function RunComments() {
  const v1 = useV1Run();
  const tr = useT();
  const { lang } = useLang();
  const rid = v1.data?.id;
  const list = useQuery({ queryKey: ["comments", rid], queryFn: () => api.v1.comments("run", rid!), enabled: !!rid });
  const [body, setBody] = useState("");
  const [days, setDays] = useState(7);
  const add = useMutation({ mutationFn: () => api.v1.addComment({ resource_type: "run", resource_id: rid!, body }),
    onSuccess: () => { setBody(""); queryClient.invalidateQueries({ queryKey: ["comments", rid] }); } });
  const resolve = useMutation({ mutationFn: (id: string) => api.v1.resolveComment(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["comments", rid] }) });
  const share = useMutation({ mutationFn: async () => {
    const rep = await api.v1.createReport(rid!);
    return api.v1.shareReport(rep.id, days);
  } });
  if (api.isOffline || !rid) {
    return <Card title={<span className="flex items-center gap-2"><MessageSquare size={16} />{tr("cmt.title")}</span>}>
      <p className="text-sm text-muted">{api.isOffline ? tr("set.apiOffline") : tr("cmt.needsV1")}</p></Card>;
  }
  return (
    <Card title={<span className="flex items-center gap-2"><MessageSquare size={16} />{tr("cmt.title")}</span>}>
      <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
        <Btn variant="ghost" disabled={share.isPending} onClick={() => share.mutate()}><Link2 size={14} />{share.isPending ? tr("cmt.creating") : tr("cmt.create")}</Btn>
        <label className="text-[12.5px] text-muted">{tr("cmt.expires")}
          <select className="ms-1 h-7 rounded border border-line bg-panel px-1" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {[1, 7, 30, 90].map((d) => <option key={d} value={d}>{tr(d > 1 ? "cmt.days" : "cmt.day", { d })}</option>)}
          </select></label>
      </div>
      {share.data && (
        <p className="mb-3 break-all rounded-md bg-brand-soft/50 p-2 text-[12.5px]">{tr("cmt.link", { date: fmtDate(share.data.expires_at, lang) })}{" "}
          <a className="text-brand underline" href={share.data.url} target="_blank" rel="noreferrer">{share.data.url}</a></p>)}
      {share.error && <p className="mb-3 text-sm text-no">{String((share.error as Error).message)}</p>}
      <ul className="space-y-2 text-sm">
        {(list.data ?? []).map((c) => (
          <li key={c.id} className={`border-s-2 ps-2 ${c.parent_id ? "ms-4" : ""} ${c.resolved ? "border-yes text-muted" : "border-line"}`}>
            <div dir="auto">{c.body}</div>
            <div className="flex items-center gap-2 text-[11px] text-faint">{fmtDate(c.created_at, lang)}
              {!c.resolved && <button className="text-brand" onClick={() => resolve.mutate(c.id)}><CheckCircle2 size={11} className="inline" /> {tr("cmt.resolve")}</button>}
              {c.resolved && <span>{tr("cmt.resolved")}</span>}</div>
          </li>))}
        {list.data?.length === 0 && <li className="text-[12.5px] text-muted">{tr("cmt.none")}</li>}
      </ul>
      <div className="mt-3 flex gap-2">
        <input className="h-8 min-w-0 flex-1 rounded-md border border-line bg-panel px-2 text-[13px]" placeholder={tr("cmt.placeholder")}
          value={body} onChange={(e) => setBody(e.target.value)} />
        <Btn disabled={!body.trim() || add.isPending} onClick={() => add.mutate()}>{tr("cmt.post")}</Btn>
      </div>
      {add.error && <p className="mt-2 text-sm text-no">{String((add.error as Error).message)}</p>}
    </Card>
  );
}
