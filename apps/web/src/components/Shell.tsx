"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import clsx from "clsx";
import * as Icons from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { NAV, t, useLang, useT } from "@/lib/i18n";
import { runLabel, useMeta, useRun, useRunId, useRuns } from "@/lib/run";
import { useApiStatus } from "@/lib/api";
import { useWakingSeconds, WarmupBanner } from "@/components/WarmupBanner";

// Sidebar groups follow the research workflow: set up, simulate, decide, govern.
const GROUPS: { en: string; ar: string; hrefs: string[] }[] = [
  { en: "", ar: "", hrefs: ["/"] },
  { en: "Research", ar: "البحث", hrefs: ["/studio/", "/live/", "/population/", "/simulation/", "/network/"] },
  { en: "Decide", ar: "القرار", hrefs: ["/scenarios/", "/business/", "/council/", "/creative/", "/reports/"] },
  { en: "Govern", ar: "الحوكمة", hrefs: ["/trust/", "/settings/"] },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const { lang, setLang } = useLang();
  const tr = useT();
  const run = useRun();
  const runs = useRuns();
  useMeta();
  const status = useApiStatus();
  const secs = useWakingSeconds();
  const offline = status === "offline";
  const pending = status === "connecting" || status === "waking";
  const { runId, setRunId } = useRunId();
  const [navOpen, setNavOpen] = useState(false);
  const menuBtn = useRef<HTMLButtonElement>(null);
  return (
    <div className="flex min-h-screen bg-bg">
      <MobileNav open={navOpen} onClose={() => { setNavOpen(false); menuBtn.current?.focus(); }} />
      <aside className="sticky top-0 hidden h-screen w-[232px] shrink-0 flex-col md:flex">
        <Brand />
        <NavGroups className="flex-1 overflow-y-auto px-3 pt-2 pb-4" />
        <ScreeningNote />
      </aside>

      <div className="flex min-w-0 flex-1 flex-col md:py-2 md:pe-2">
        <div className="flex min-h-full flex-1 flex-col border-line bg-panel md:rounded-xl md:border md:shadow-card">
          <header className="sticky top-0 z-20 flex min-h-14 flex-wrap items-center gap-x-3 gap-y-2 border-b border-line bg-panel/90 px-4 py-2.5 backdrop-blur sm:px-6 md:rounded-t-xl">
            <button ref={menuBtn} type="button" onClick={() => setNavOpen(true)} aria-expanded={navOpen} aria-controls="mobile-nav"
              aria-label={t(lang, "Open navigation", "افتح القائمة")}
              className="grid h-8 w-8 shrink-0 place-items-center rounded-md border border-line bg-panel text-ink shadow-card hover:bg-subtle md:hidden">
              <Icons.Menu size={16} aria-hidden />
            </button>
            <label htmlFor="run-picker" className="sr-only">{t(lang, "Run", "التشغيل")}</label>
            <div className="relative flex min-w-0 flex-1 items-center sm:flex-none">
              <Icons.Database size={14} aria-hidden className="pointer-events-none absolute start-2.5 text-faint" />
              <select id="run-picker"
                className="h-8 w-full min-w-0 max-w-[22rem] appearance-none truncate sm:w-auto rounded-md border border-line bg-panel ps-8 pe-8 text-[13px] font-medium shadow-card hover:border-line-strong"
                value={runId ?? "demo"}
                onChange={(e) => setRunId(e.target.value === "demo" ? null : e.target.value)}>
                <option value="demo">{tr("shell.demoRun")}</option>
                {runId !== null && !runs.data?.some((r) => r.id === runId) && <option value={runId}>{tr("shell.savedRun")}</option>}
                {runs.data?.map((r) => (
                  <option key={r.id} value={r.id} disabled={r.status !== "completed"}>
                    {runLabel(r, lang)}{r.status !== "completed" ? ` (${r.status})` : ""}
                  </option>
                ))}
              </select>
              <Icons.ChevronsUpDown size={14} aria-hidden className="pointer-events-none absolute end-2.5 text-faint" />
            </div>
            {run.data && (
              <div className="hidden items-center gap-1.5 text-[12px] text-muted lg:flex">
                {[[tr("shell.engine"), run.data.engine], ["n", String(run.data.study.n)], [tr("shell.scenarios"), String(run.data.variants.length)], [tr("shell.seed"), String(run.data.study.seed)]].map(([k, v]) => (
                  <span key={k} className="rounded-md bg-subtle px-1.5 py-0.5"><span className="text-faint">{k}</span> <span className="mono text-ink">{v}</span></span>
                ))}
              </div>
            )}
            <div className="ms-auto flex items-center gap-3">
              <span className={clsx("inline-flex items-center gap-1.5 text-[12px]", offline ? "text-accent" : "text-muted")}>
                <span aria-hidden className="relative flex h-2 w-2">
                  {status === "online" && <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[#30a46c] opacity-40" />}
                  <span className={clsx("relative inline-flex h-2 w-2 rounded-full", offline ? "bg-accent" : pending ? "bg-faint" : "bg-[#30a46c]")} />
                </span>
                <span className={clsx(lang === "ar" && "ar")}>
                  {status === "connecting" ? t(lang, "Connecting…", "جارٍ الاتصال…")
                    : status === "waking" ? <>{t(lang, "Waking up…", "جارٍ التشغيل…")} <span className="num" dir="ltr">{secs ?? 0} {t(lang, "s", "ث")}</span></>
                    : offline ? t(lang, "Offline · cached data", "غير متصل · بيانات محفوظة")
                    : t(lang, "API connected", "الخادم متصل")}
                </span>
              </span>
              <div role="group" aria-label="Language" className="flex items-center rounded-md bg-subtle p-0.5 text-[12px]">
                {(["en", "ar"] as const).map((l) => (
                  <button key={l} onClick={() => setLang(l)} aria-pressed={lang === l}
                    className={clsx("h-7 rounded-[5px] px-2.5 font-medium transition-colors",
                      lang === l ? "bg-panel text-ink shadow-card ring-1 ring-line" : "text-muted hover:text-ink")}>
                    {l === "en" ? "EN" : "عربي"}
                  </button>
                ))}
              </div>
            </div>
          </header>
          <WarmupBanner />
          <main className="mx-auto w-full min-w-0 max-w-[1320px] flex-1 px-4 py-6 sm:px-6 sm:py-8 lg:px-10">{children}</main>
        </div>
      </div>
    </div>
  );
}

function Brand() {
  return (
    <div className="flex h-14 items-center gap-2.5 px-4">
      <span aria-hidden className="grid h-7 w-7 place-items-center rounded-md bg-ink text-[13px] font-semibold text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.15)]">ص</span>
      <span className="flex min-w-0 flex-col leading-tight">
        <span className="truncate text-[13.5px] font-semibold">Sout El Share3</span>
        <span className="ar text-[11px] leading-tight text-faint">صوت الشارع</span>
      </span>
    </div>
  );
}

/** The navigation groups, shared by the desktop sidebar and the mobile drawer so they cannot diverge. */
function NavGroups({ className, onNavigate, label = "Main" }: { className?: string; onNavigate?: () => void; label?: string }) {
  const path = usePathname();
  const { lang } = useLang();
  return (
<nav aria-label={label} className={clsx("space-y-5", className)}>
      {GROUPS.map((g) => (
        <div key={g.en || "home"}>
          {g.en && <div className={clsx("mb-1 px-2 text-[11.5px] font-medium text-faint", lang === "ar" && "ar")}>{lang === "ar" ? g.ar : g.en}</div>}
          <ul className="space-y-px">
            {g.hrefs.map((h) => {
              const n = NAV.find((x) => x.href === h)!;
              const Icon = (Icons as unknown as Record<string, Icons.LucideIcon>)[n.icon] ?? Icons.Circle;
              const active = h === "/" ? path === "/" : path.startsWith(h.replace(/\/$/, ""));
              return (
                <li key={h}>
                  <Link href={h} onClick={onNavigate} aria-current={active ? "page" : undefined}
                    className={clsx("flex h-8 items-center gap-2.5 rounded-md px-2 text-[13.5px] transition-colors",
                      active ? "bg-panel font-medium text-ink shadow-card ring-1 ring-line" : "text-muted hover:bg-[#f0f0f0] hover:text-ink")}>
                    <Icon size={16} strokeWidth={1.75} aria-hidden className={active ? "text-ink" : "text-faint"} />
                    <span className={clsx("truncate", lang === "ar" && "ar")}>{lang === "ar" ? n.ar : n.en}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function ScreeningNote() {
  const { lang } = useLang();
  return (
    <div className="m-3 rounded-lg border border-line bg-panel p-3 text-[12px] leading-snug text-muted">
      <div className="mb-1 flex items-center gap-1.5 font-medium text-ink"><Icons.FlaskConical size={13} aria-hidden /> {t(lang, "Screening tool", "أداة فرز مبدئي")}</div>
      {t(lang, "Simulated responses, not a survey replacement.", "ردود محاكاة، مش بديل عن البحث الميداني.")}
    </div>
  );
}

// Below md: a modal drawer from the inline start with focus trap, Escape and backdrop to close, closes on navigation.
function MobileNav({ open, onClose }: { open: boolean; onClose: () => void }) {
  const path = usePathname();
  const { lang, setLang } = useLang();
  const panel = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  close.current = onClose;
  const first = useRef(path);
  useEffect(() => {
    if (first.current === path) return;
    first.current = path;
    close.current();
  }, [path]);
  useEffect(() => {
    if (!open) return;
    document.body.style.overflow = "hidden";
    const focusables = () => [...(panel.current?.querySelectorAll<HTMLElement>("a[href], button:not([disabled])") ?? [])];
    (panel.current?.querySelector<HTMLElement>("nav a[href]") ?? focusables()[0])?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); close.current(); return; }
      if (e.key !== "Tab") return;
      const f = focusables();
      if (!f.length) return;
      const i = f.indexOf(document.activeElement as HTMLElement);
      if (e.shiftKey && i <= 0) { e.preventDefault(); f[f.length - 1].focus(); }
      else if (!e.shiftKey && i === f.length - 1) { e.preventDefault(); f[0].focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); document.body.style.overflow = ""; };
  }, [open]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 md:hidden">
      <div aria-hidden className="absolute inset-0 bg-black/30" onClick={onClose} />
      <div id="mobile-nav" ref={panel} role="dialog" aria-modal="true" aria-label={t(lang, "Main navigation", "القائمة الرئيسية")}
        className="drawer-in absolute inset-y-0 start-0 flex w-[min(85vw,300px)] flex-col bg-bg shadow-pop">
        <div className="flex items-center justify-between pe-3">
          <Brand />
          <button type="button" onClick={onClose} aria-label={t(lang, "Close navigation", "اقفل القائمة")}
            className="grid h-8 w-8 place-items-center rounded-md text-muted hover:bg-subtle hover:text-ink"><Icons.X size={16} aria-hidden /></button>
        </div>
        <NavGroups className="flex-1 overflow-y-auto px-3 pt-2 pb-4" onNavigate={onClose} label="Main navigation" />
        <div role="group" aria-label="Language" className="mx-3 flex items-center rounded-md bg-subtle p-0.5 text-[12px]">
          {(["en", "ar"] as const).map((l) => (
            <button key={l} onClick={() => setLang(l)} aria-pressed={lang === l}
              className={clsx("h-7 flex-1 rounded-[5px] px-2.5 font-medium", lang === l ? "bg-panel text-ink shadow-card ring-1 ring-line" : "text-muted hover:text-ink")}>
              {l === "en" ? "EN" : "عربي"}
            </button>
          ))}
        </div>
        <ScreeningNote />
      </div>
    </div>
  );
}
