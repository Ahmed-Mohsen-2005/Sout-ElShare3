"use client";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { Run, RunListEntry, RunRef } from "@ses/api-client";
import { MotionConfig } from "framer-motion";
import { api } from "./api";

const qc = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false, refetchOnWindowFocus: false } } });

// The run every screen shows: a run reference (v1 id "run-...", or a legacy integer as digits), or the cached demo (null).
const RunCtx = createContext<{ runId: RunRef | null; setRunId: (ref: RunRef | null) => void }>({ runId: null, setRunId: () => {} });

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <QueryClientProvider client={qc}>
      {/* Animations follow the system "reduce motion" setting (issue #113). */}
      <MotionConfig reducedMotion="user">
        <RunProvider>{children}</RunProvider>
      </MotionConfig>
    </QueryClientProvider>
  );
}

const isV1 = (ref: RunRef) => !/^\d+$/.test(ref);

// Which run to show: ?run=<demo|run-...|digits> in the URL, else a choice made in this tab, else the newest completed run
// in the list, else the cached demo run. A choice is written back to ?run= (no navigation) and to this tab's storage.
function RunProvider({ children }: { children: React.ReactNode }) {
  // The person's choice in this tab (from ?run=, this tab's storage or a click); null until they made one.
  const [chosen, setChosen] = useState<{ ref: RunRef | null } | null>(null);
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => api.runList() });
  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get("run") ?? sessionStorage.getItem("ses-run");
    if (q) setChosen({ ref: q === "demo" ? null : q }); // eslint-disable-line react-hooks/set-state-in-effect -- the URL and storage are read after mount on purpose: reading them during render would not match the static HTML (hydration)
  }, []);
  const choose = useCallback((ref: RunRef | null) => {
    setChosen({ ref });
    const v = ref ?? "demo";
    sessionStorage.setItem("ses-run", v);
    const url = new URL(window.location.href);
    url.searchParams.set("run", v);
    window.history.replaceState(window.history.state, "", url);
  }, []);
  const newest = runs.data?.find((r) => r.status === "completed")?.id ?? null;
  const picked = chosen ? chosen.ref : newest;
  // A legacy integer that the list knows under a v1 id is shown as that id (old runs without one keep their integer).
  const hit = picked && !isV1(picked) ? runs.data?.find((r) => r.legacy_run_id === Number(picked) && isV1(r.id)) : undefined;
  const runId = hit ? hit.id : picked;
  const value = useMemo(() => ({ runId, setRunId: choose }), [runId, choose]);
  return <RunCtx.Provider value={value}>{children}</RunCtx.Provider>;
}

export const useRunId = () => useContext(RunCtx);

export function useRun() {
  const { runId } = useRunId();
  return useQuery<Run>({ queryKey: ["run", runId], queryFn: () => (runId === null ? api.demo() : api.runResult(runId)) });
}

// The v1 run behind the selected run (council, next test, futures, exports). null for the cached demo or for runs
// made before API v1, which have no v1 counterpart.
export function useV1Run() {
  const { runId } = useRunId();
  return useQuery({
    queryKey: ["v1run", runId],
    queryFn: async () => {
      if (runId === null || api.isOffline) return null;
      try { return isV1(runId) ? await api.v1.run(runId) : await api.v1.runForLegacy(Number(runId)); } catch { return null; }
    },
  });
}

/** Saved runs, newest first (v1 list, or the legacy list on an older API). */
export function useRuns() {
  return useQuery({ queryKey: ["runs"], queryFn: () => api.runList() });
}

/** After a run completes: select it if the list knows its v1 id, else the newest completed run (older API). */
export async function selectFinishedRun(v1Id: string | null, setRunId: (ref: RunRef | null) => void) {
  const list = await qc.fetchQuery({ queryKey: ["runs"], queryFn: () => api.runList(), staleTime: 0 });
  const hit = v1Id ? list.find((r) => r.id === v1Id) : undefined;
  const pick = hit ?? list.find((r) => r.status === "completed");
  if (pick) setRunId(pick.id);
}

export function useMeta() {
  return useQuery({ queryKey: ["meta"], queryFn: () => api.meta() });
}

export { qc as queryClient };

/** "{study title or first scenario} · {engine} · n={size} · {date}"; parts an older API cannot give are left out. */
export function runLabel(r: RunListEntry, lang: "en" | "ar" = "en") {
  const date = new Date(r.created_at).toLocaleDateString(lang === "ar" ? "ar-EG" : "en-GB", { day: "numeric", month: "short" });
  return [r.study_title ?? r.scenario_names[0] ?? r.title, r.engine, r.sample_size != null ? `n=${r.sample_size}` : null, date]
    .filter(Boolean).join(" · ");
}
