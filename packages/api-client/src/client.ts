import demoFixture from "../fixtures/demo_run.json";
import type { Meta, Run, RunListItem, StudyInput } from "./types";
import type * as V1 from "../../shared-types/index";

// Mode: "mock" serves the bundled cached run (no backend needed); "api" calls FastAPI;
// "auto" (default) tries the API and falls back to the fixture if it is unreachable.
export type ApiMode = "auto" | "api" | "mock";

export interface ClientOptions {
  baseUrl?: string;
  mode?: ApiMode;
}

const demo = demoFixture as unknown as Run;

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export function createClient({ baseUrl = "", mode = "auto" }: ClientOptions = {}) {
  let offline = mode === "mock";

  async function call<T>(path: string, body?: unknown): Promise<T> {
    const r = await fetch(baseUrl + path, body === undefined ? {} : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!r.ok) {
      let msg = r.statusText;
      try { msg = (await r.json()).detail ?? msg; } catch { /* not json */ }
      throw new ApiError(r.status, String(msg));
    }
    return r.json() as Promise<T>;
  }

  // GETs fall back to the fixture in auto mode; POSTs never fake a result.
  async function get<T>(path: string, fallback: () => T): Promise<T> {
    if (offline) return fallback();
    try {
      return await call<T>(path);
    } catch (e) {
      if (mode === "auto" && !(e instanceof ApiError)) {
        // Only an unreachable /api/meta means the backend is down; other failures
        // (e.g. a 500 without CORS headers) fall back without flagging offline.
        if (path === "/api/meta") offline = true;
        return fallback();
      }
      throw e;
    }
  }

  return {
    get isOffline() { return offline; },
    meta: () => get<Meta>("/api/meta", () => demo.meta as Meta),
    demo: () => get<Run>("/api/demo", () => demo),
    runs: () => get<RunListItem[]>("/api/runs", () => []),
    run: (id: number) => get<Run>(`/api/runs/${id}`, () => demo),
    reportUrl: (id?: number) => baseUrl + (id ? `/api/runs/${id}/report` : "/api/demo/report"),
    parseBrief: (text: string) => {
      if (offline) throw new ApiError(0, "Backend offline: brief parsing needs the API");
      return call<Partial<StudyInput> & { parsed_by: string }>("/api/brief", { text });
    },
    // ---- API v1 (generated shared types, packages/shared-types). Live only: never faked offline.
    v1: {
      studies: () => call<V1.Study[]>("/api/v1/studies"),
      coverage: () => call<V1.DataCoverage>("/api/v1/population/coverage"),
      trust: () => call<V1.TrustOverview>("/api/v1/trust/overview"),
      startPipeline: (text: string, title?: string) => call<V1.PipelineState>("/api/v1/pipeline", { text, title }),
      pipeline: (studyId: string) => call<V1.PipelineState>(`/api/v1/pipeline/${studyId}`),
      study: (studyId: string) => call<V1.Study>(`/api/v1/studies/${studyId}`),
      design: (studyId: string) => call<V1.StudyDesign>(`/api/v1/studies/${studyId}/design`),
      scenarios: (studyId: string) => call<V1.Scenario[]>(`/api/v1/studies/${studyId}/scenarios`),
      approve: (studyId: string) => call<V1.Study>(`/api/v1/studies/${studyId}/approve`, {}),
      resume: (studyId: string, engine: "auto" | "llm" | "rules" = "auto", seed = 7) =>
        call<V1.PipelineState>(`/api/v1/pipeline/${studyId}/resume`, { engine, seed }),
      run: (runId: string) => call<V1.SimulationRun>(`/api/v1/runs/${runId}`),
      cancel: (runId: string) => call<V1.SimulationRun>(`/api/v1/runs/${runId}/cancel`, {}),
      eventsUrl: (runId: string, after = -1) => `${baseUrl}/api/v1/runs/${runId}/events?after=${after}`,
      reportUrl: (reportId: string) => `${baseUrl}/api/v1/reports/${reportId}/download`,
    },
    runStudy: (study: StudyInput) => {
      if (offline) throw new ApiError(0, "Backend offline: start the API to run a new study");
      return call<Run>("/api/study", study);
    },
  };
}

export type ApiClient = ReturnType<typeof createClient>;
export { demo as demoRun };
