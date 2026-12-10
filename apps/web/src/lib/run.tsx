"use client";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useState } from "react";
import type { Run } from "@ses/api-client";
import { api } from "./api";

const qc = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false, refetchOnWindowFocus: false } } });

// The run every screen shows: a saved run id, or the cached demo run (null).
const RunCtx = createContext<{ runId: number | null; setRunId: (id: number | null) => void }>({ runId: null, setRunId: () => {} });

export function Providers({ children }: { children: React.ReactNode }) {
  const [runId, setRunId] = useState<number | null>(null);
  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get("run") ?? localStorage.getItem("ses-run");
    if (q && q !== "demo") setRunId(Number(q));
  }, []);
  const choose = (id: number | null) => {
    setRunId(id);
    localStorage.setItem("ses-run", id === null ? "demo" : String(id));
  };
  return (
    <QueryClientProvider client={qc}>
      <RunCtx.Provider value={{ runId, setRunId: choose }}>{children}</RunCtx.Provider>
    </QueryClientProvider>
  );
}

export const useRunId = () => useContext(RunCtx);

export function useRun() {
  const { runId } = useRunId();
  return useQuery<Run>({ queryKey: ["run", runId], queryFn: () => (runId === null ? api.demo() : api.run(runId)) });
}

export function useRuns() {
  return useQuery({ queryKey: ["runs"], queryFn: () => api.runs() });
}

export function useMeta() {
  return useQuery({ queryKey: ["meta"], queryFn: () => api.meta() });
}

export { qc as queryClient };
