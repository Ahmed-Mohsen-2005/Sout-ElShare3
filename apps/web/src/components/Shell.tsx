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
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-e border-line bg-[#0f2a33] text-slate-100 md:flex">
        <div className="px-5 pt-5 pb-4">
          <div className="text-lg font-bold tracking-tight">Sout El Share3</div>
          <div className="ar text-sm text-slate-300">صوت الشارع</div>
        </div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2">
          {NAV.map((n) => {
            const Icon = (Icons as unknown as Record<string, Icons.LucideIcon>)[n.icon] ?? Icons.Circle;
            const active = n.href === "/" ? path === "/" : path.startsWith(n.href.replace(/\/$/, ""));
            return (
              <Link key={n.href} href={n.href}
                className={clsx("flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm",
                  active ? "bg-white/12 font-medium text-white" : "text-slate-300 hover:bg-white/6 hover:text-white")}>
                <Icon size={16} />
                <span className={lang === "ar" ? "ar" : ""}>{lang === "ar" ? n.ar : n.en}</span>
              </Link>
            );
          })}
        </nav>
        <div className="border-t border-white/10 p-3 text-[11px] leading-snug text-slate-400">
          {t(lang, "Screening tool: simulated responses, not a survey replacement.", "أداة فرز مبدئي: ردود محاكاة، مش بديل عن البحث الميداني.")}
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex flex-wrap items-center gap-3 border-b border-line bg-bg/90 px-6 py-2.5 backdrop-blur">
          <span className="text-xs text-muted">{t(lang, "Run", "التشغيل")}</span>
          <select className="max-w-md rounded-md border border-line bg-panel px-2 py-1 text-xs"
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
          <span className={clsx("rounded-full px-2 py-0.5 text-[11px] font-medium",
            offline ? "bg-amber-100 text-amber-800" : "bg-emerald-100 text-emerald-800")}>
            {meta.isLoading ? "connecting…" : offline ? "offline: cached fixture" : "API connected"}
          </span>
          <div className="ms-auto flex items-center gap-1 rounded-lg border border-line bg-panel p-0.5 text-xs">
            {(["en", "ar"] as const).map((l) => (
              <button key={l} onClick={() => setLang(l)}
                className={clsx("rounded-md px-2 py-0.5", lang === l ? "bg-brand text-white" : "text-muted")}>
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
