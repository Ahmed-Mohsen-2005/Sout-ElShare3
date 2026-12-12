"use client";
import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, CloudOff, Loader2, RotateCw } from "lucide-react";
import { api, useApiStatus } from "@/lib/api";
import { useLang, useT } from "@/lib/i18n";

/** Whole seconds since the current wake-up began, ticking every second while the backend is waking. */
export function useWakingSeconds(): number | null {
  const status = useApiStatus();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (status !== "waking") return;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [status]);
  const since = api.waitingSince;
  return status === "waking" && since !== null ? Math.max(0, Math.floor((now - since) / 1000)) : null;
}

/** Tooltip for run-starting buttons while the free backend is starting. */

// The free Render API sleeps after ~15 idle minutes and takes up to a minute to start. Say so, with a timer,
// instead of a silent "Connecting…" or a silent switch to the cached demo run.
export function WarmupBanner() {
  const status = useApiStatus();
  const secs = useWakingSeconds();
  const { lang } = useLang();
  const tr = useT();
  const qc = useQueryClient();
  // State follows status changes while rendering (React's "adjust state when a value changes" pattern), so no effect
  // has to set state: whether this page saw the backend waking, the previous status, and the 3-second "ready" note.
  const [sawWaking, setSawWaking] = useState(false);
  if (status === "waking" && !sawWaking) setSawWaking(true);
  const [prev, setPrev] = useState(status);
  const [ready, setReady] = useState(false);
  const [refresh, setRefresh] = useState(0);
  if (status !== prev) {
    setPrev(status);
    const saw = sawWaking || status === "waking";
    if (status === "online" && (prev === "waking" || prev === "offline" || (prev === "connecting" && saw))) {
      setRefresh((n) => n + 1);
      if (saw) setReady(true);
    }
  }
  // Anything fetched before (or the cached fallback) is replaced with live data.
  useEffect(() => { if (refresh) void qc.invalidateQueries(); }, [refresh, qc]);
  useEffect(() => {
    if (!ready) return;
    const id = setTimeout(() => setReady(false), 3000);
    return () => clearTimeout(id);
  }, [ready]);

  const box = "flex items-start gap-2.5 border-b px-6 py-2.5 text-[13px] leading-snug";
  if (status === "waking") {
    return (
      <div role="status" aria-live="polite" className={`${box} border-[#fde2bf] bg-[#fff8ee] text-ink`}>
        <Loader2 size={15} aria-hidden className="mt-0.5 shrink-0 animate-spin text-accent motion-reduce:animate-none" />
        <div className="min-w-0 flex-1">
          <p className={lang === "ar" ? "ar" : undefined}>
            {tr("warm.wakingUpTheBackend")}{" "}
            <span className="num" dir="ltr">({secs ?? 0} {tr("warm.s")})</span>
          </p>
          <div aria-hidden className="mt-2 h-1 overflow-hidden rounded-full bg-[#fde2bf]">
            <div className="warmup-bar h-full w-1/3 rounded-full bg-accent" />
          </div>
        </div>
      </div>
    );
  }
  if (status === "offline" && sawWaking) {
    return (
      <div role="status" aria-live="polite" className={`${box} border-[#fde2bf] bg-[#fff4e5] text-accent`}>
        <CloudOff size={15} aria-hidden className="mt-0.5 shrink-0" />
        <p className={`min-w-0 flex-1 ${lang === "ar" ? "ar" : ""}`}>
          {tr("warm.theBackendDidNot")}
        </p>
        <button onClick={() => void api.warmUp()}
          className="inline-flex h-7 shrink-0 items-center gap-1.5 rounded-md border border-line bg-panel px-2.5 text-[12.5px] font-medium text-ink shadow-card hover:bg-subtle">
          <RotateCw size={13} aria-hidden /> {tr("warm.tryAgain")}
        </button>
      </div>
    );
  }
  if (ready) {
    return (
      <div role="status" aria-live="polite" className={`${box} border-[#c4e8d1] bg-[#effaf3] text-[#18794e]`}>
        <CheckCircle2 size={15} aria-hidden className="mt-0.5 shrink-0" />
        <p className={lang === "ar" ? "ar" : undefined}>{tr("warm.backendReadyShowingLive")}</p>
      </div>
    );
  }
  return null;
}
