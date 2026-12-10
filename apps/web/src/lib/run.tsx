"use client";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useState } from "react";
import type { Run } from "@ses/api-client";
import { api } from "./api";

const qc = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false, refetchOnWindowFocus: false } } });

// The run every screen shows: a saved run id, or the cached demo run (null).
const RunCtx = createContext<{ runId: number | null; setRunId: (id: number | null) => void }>({ runId: null, setRunId: () => {} });

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <QueryClientProvider client={qc}>
      <RunProvider>{children}</RunProvider>
    </QueryClientProvider>
  );
}

// Which run to show: ?run=<id|demo> in the URL, else a choice made in this tab, else the newest saved run
// (so a fresh live run is what every screen shows), else the cached demo run when there is none or the API is down.
function RunProvider({ children }: { children: React.ReactNode }) {
  const [runId, setRunId] = useState<number | null>(null);
  const [explicit, setExplicit] = useState(false);
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => api.runs() });
  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get("run") ?? sessionStorage.getItem("ses-run");
    if (q) { setExplicit(true); setRunId(q === "demo" ? null : Number(q)); }
  }, []);
  const newest = runs.data?.length ? Math.max(...runs.data.map((r) => r.id)) : null;
  useEffect(() => { if (!explicit && newest !== null) setRunId(newest); }, [explicit, newest]);
  const choose = (id: number | null) => {
    setExplicit(true);
    setRunId(id);
    sessionStorage.setItem("ses-run", id === null ? "demo" : String(id));
  };
  return <RunCtx.Provider value={{ runId, setRunId: choose }}>{children}</RunCtx.Provider>;
}

export const useRunId = () => useContext(RunCtx);

export function useRun() {
  const { runId } = useRunId();
  return useQuery<Run>({ queryKey: ["run", runId], queryFn: () => (runId === null ? api.demo() : api.run(runId)) });
}

// The v1 run behind the selected run (council, next test, futures, exports). null for the cached demo or for runs
// made before API v1, which have no v1 counterpart.
export function useV1Run() {
  const { runId } = useRunId();
  return useQuery({
    queryKey: ["v1run", runId],
    queryFn: async () => {
      if (runId === null || api.isOffline) return null;
      try { return await api.v1.runForLegacy(runId); } catch { return null; }
    },
  });
}

export function useRuns() {
  return useQuery({ queryKey: ["runs"], queryFn: () => api.runs() });
}

export function useMeta() {
  return useQuery({ queryKey: ["meta"], queryFn: () => api.meta() });
}

export { qc as queryClient };
