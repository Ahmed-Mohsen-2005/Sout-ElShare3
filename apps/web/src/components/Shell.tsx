"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import clsx from "clsx";
import * as Icons from "lucide-react";
import { NAV, t, useLang } from "@/lib/i18n";
import { useMeta, useRun, useRunId, useRuns } from "@/lib/run";
import { api } from "@/lib/api";

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { lang, setLang } = useLang();
  const run = useRun();
  const runs = useRuns();
  const meta = useMeta();
  const offline = meta.isSuccess && api.isOffline;
  const { runId, setRunId } = useRunId();
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-56 shrink-0 flex-col border-e border-line bg-panel md:flex">
        <div className="flex h-12 items-center gap-2 border-b border-line px-4">
          <span aria-hidden className="grid h-6 w-6 place-items-center rounded-sm bg-ink text-[11px] font-semibold text-white">ص</span>
          <span className="flex flex-col leading-tight">
            <span className="whitespace-nowrap text-[13px] font-semibold">Sout El Share3</span>
            <span className="ar text-[11px] leading-tight text-muted">صوت الشارع</span>
          </span>
        </div>
        <nav aria-label="Main" className="flex-1 overflow-y-auto py-2">
          {NAV.map((n) => {
            const Icon = (Icons as unknown as Record<string, Icons.LucideIcon>)[n.icon] ?? Icons.Circle;
            const active = n.href === "/" ? path === "/" : path.startsWith(n.href.replace(/\/$/, ""));
            return (
              <Link key={n.href} href={n.href}
                aria-current={active ? "page" : undefined}
                className={clsx("flex items-center gap-2.5 border-s-2 px-4 py-[7px] text-[13px]",
                  active ? "border-brand bg-bg font-medium text-ink" : "border-transparent text-muted hover:bg-bg hover:text-ink")}>
                <Icon size={15} strokeWidth={1.75} aria-hidden />
                <span className={lang === "ar" ? "ar" : ""}>{lang === "ar" ? n.ar : n.en}</span>
              </Link>
            );
          })}
        </nav>
        <div className="border-t border-line p-4 text-[11px] leading-snug text-muted">
          {t(lang, "Screening tool: simulated responses, not a survey replacement.", "أداة فرز مبدئي: ردود محاكاة، مش بديل عن البحث الميداني.")}
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex min-h-12 flex-wrap items-center gap-3 border-b border-line bg-panel px-6 py-2">
          <label htmlFor="run-picker" className="text-xs text-muted">{t(lang, "Run", "التشغيل")}</label>
          <select id="run-picker" className="h-8 max-w-md rounded-md border border-line-strong bg-panel px-2 text-xs"
            value={runId === null ? "demo" : runId}
            onChange={(e) => setRunId(e.target.value === "demo" ? null : Number(e.target.value))}>
            <option value="demo">Cached demo run (Dakahlia grocery delivery)</option>
            {runs.data?.map((r) => <option key={r.id} value={r.id}>#{r.id} {r.title}</option>)}
          </select>
          {run.data && (
            <span className="text-xs text-muted">
              engine <b>{run.data.engine}</b> · n={run.data.study.n} · {run.data.variants.length} scenarios · seed {run.data.study.seed}
            </span>
          )}
          <span className={clsx("inline-flex items-center gap-1.5 text-[11px]", offline ? "text-accent" : "text-muted")}>
            <i aria-hidden className={clsx("h-1.5 w-1.5 rounded-full", offline ? "bg-accent" : "bg-yes")} />
            {meta.isLoading ? "connecting…" : offline ? "offline: cached fixture" : "API connected"}
          </span>
          <div role="group" aria-label="Language" className="ms-auto flex items-center rounded-md border border-line-strong text-xs">
            {(["en", "ar"] as const).map((l) => (
              <button key={l} onClick={() => setLang(l)}
                aria-pressed={lang === l}
                className={clsx("h-7 px-2.5", lang === l ? "bg-ink text-white" : "text-muted hover:text-ink")}>
                {l === "en" ? "EN" : "عربي"}
              </button>
            ))}
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-6 py-6">{children}</main>
      </div>
    </div>
  );
}
