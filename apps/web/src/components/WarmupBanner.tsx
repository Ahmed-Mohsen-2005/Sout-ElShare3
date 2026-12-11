"use client";
import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, CloudOff, Loader2, RotateCw } from "lucide-react";
import { api, useApiStatus } from "@/lib/api";
import { t, useLang } from "@/lib/i18n";

/** Whole seconds since the current wake-up began, ticking every second while the backend is waking. */
export function useWakingSeconds(): number | null {
  const status = useApiStatus();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (status !== "waking") return;
    setNow(Date.now());
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [status]);
  const since = api.waitingSince;
  return status === "waking" && since !== null ? Math.max(0, Math.floor((now - since) / 1000)) : null;
}

/** Tooltip for run-starting buttons while the free backend is starting. */
export const WAITING_TIP = { en: "Waiting for the backend to wake up", ar: "في انتظار تشغيل الخادم" };

// The free Render API sleeps after ~15 idle minutes and takes up to a minute to start. Say so, with a timer,
// instead of a silent "Connecting…" or a silent switch to the cached demo run.
export function WarmupBanner() {
  const status = useApiStatus();
  const secs = useWakingSeconds();
  const { lang } = useLang();
  const qc = useQueryClient();
  const sawWaking = useRef(false);
  const prev = useRef(status);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (status === "waking") sawWaking.current = true;
    const was = prev.current;
    prev.current = status;
    if (status === "online" && (was === "waking" || was === "offline" || (was === "connecting" && sawWaking.current))) {
      // Anything fetched before (or the cached fallback) is replaced with live data.
      void qc.invalidateQueries();
      if (sawWaking.current) {
        setReady(true);
        const id = setTimeout(() => setReady(false), 3000);
        return () => clearTimeout(id);
      }
    }
  }, [status, qc]);

  const box = "flex items-start gap-2.5 border-b px-6 py-2.5 text-[13px] leading-snug";
  if (status === "waking") {
    return (
      <div role="status" aria-live="polite" className={`${box} border-[#fde2bf] bg-[#fff8ee] text-ink`}>
        <Loader2 size={15} aria-hidden className="mt-0.5 shrink-0 animate-spin text-accent motion-reduce:animate-none" />
        <div className="min-w-0 flex-1">
          <p className={lang === "ar" ? "ar" : undefined}>
            {t(lang, "Waking up the backend… Our free server sleeps when nobody uses it. This usually takes under a minute.",
              "جارٍ تشغيل الخادم… الخادم المجاني يتوقف عند عدم الاستخدام، وعادةً يستغرق ذلك أقل من دقيقة.")}{" "}
            <span className="num" dir="ltr">({secs ?? 0} {t(lang, "s", "ث")})</span>
          </p>
          <div aria-hidden className="mt-2 h-1 overflow-hidden rounded-full bg-[#fde2bf]">
            <div className="warmup-bar h-full w-1/3 rounded-full bg-accent" />
          </div>
        </div>
      </div>
    );
  }
  if (status === "offline" && sawWaking.current) {
    return (
      <div role="status" aria-live="polite" className={`${box} border-[#fde2bf] bg-[#fff4e5] text-accent`}>
        <CloudOff size={15} aria-hidden className="mt-0.5 shrink-0" />
        <p className={`min-w-0 flex-1 ${lang === "ar" ? "ar" : ""}`}>
          {t(lang, "The backend did not wake up. Showing the cached demo run (simulated, not live).",
            "الخادم لم يبدأ. يتم عرض تشغيل العرض المحفوظ (محاكاة، وليس بيانات حية).")}
        </p>
        <button onClick={() => void api.warmUp()}
          className="inline-flex h-7 shrink-0 items-center gap-1.5 rounded-md border border-line bg-panel px-2.5 text-[12.5px] font-medium text-ink shadow-card hover:bg-subtle">
          <RotateCw size={13} aria-hidden /> {t(lang, "Try again", "حاول مرة أخرى")}
        </button>
      </div>
    );
  }
  if (ready) {
    return (
      <div role="status" aria-live="polite" className={`${box} border-[#c4e8d1] bg-[#effaf3] text-[#18794e]`}>
        <CheckCircle2 size={15} aria-hidden className="mt-0.5 shrink-0" />
        <p className={lang === "ar" ? "ar" : undefined}>{t(lang, "Backend ready. Showing live data.", "الخادم جاهز. يتم عرض البيانات الحية.")}</p>
      </div>
    );
  }
  return null;
}
