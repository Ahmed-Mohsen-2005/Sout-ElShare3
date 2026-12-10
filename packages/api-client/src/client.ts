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
  /** notApi: the answer did not come from the API (an HTML error page from a static host without the backend). */
  constructor(public status: number, message: string, public notApi = false) {
    super(message);
  }
}

export function createClient({ baseUrl = "", mode = "auto" }: ClientOptions = {}) {
  let offline = mode === "mock";

  async function call<T>(path: string, body?: unknown, method: "POST" | "PATCH" = "POST"): Promise<T> {
    const r = await fetch(baseUrl + path, body === undefined ? {} : {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!r.ok) {
      let msg = r.statusText;
      const isJson = (r.headers.get("content-type") ?? "").includes("json");
      try { msg = (await r.json()).detail ?? msg; } catch { /* not json */ }
      throw new ApiError(r.status, String(msg), !isJson && (r.status === 404 || r.status === 405));
    }
    return r.json() as Promise<T>;
  }

  // GETs fall back to the fixture in auto mode; POSTs never fake a result.
  async function get<T>(path: string, fallback: () => T): Promise<T> {
    if (offline) return fallback();
    try {
      return await call<T>(path);
    } catch (e) {
      // A static host without the API (e.g. a web-only deploy) answers /api/* with a 404 HTML page: offline too.
      // A real API 404 is JSON and still throws.
      const noApi = e instanceof ApiError && e.notApi;
      if (mode === "auto" && (!(e instanceof ApiError) || noApi)) {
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
      approve: (studyId: string, body: V1.ApproveRequest = {}) => call<V1.Study>(`/api/v1/studies/${studyId}/approve`, body),
      // Research Studio (M4-03): brief agent v2, then a study built step by step and approved by a person.
      brief: (text: string) => call<V1.BriefResult>("/api/v1/brief", { text }),
      createStudy: (body: V1.StudyCreate) => call<V1.Study>("/api/v1/studies", body),
      setAudience: (studyId: string, body: V1.AudienceCreate) => call<V1.AudienceDefinition>(`/api/v1/studies/${studyId}/audience`, body),
      addScenario: (studyId: string, body: V1.ScenarioCreate) => call<V1.Scenario>(`/api/v1/studies/${studyId}/scenarios`, body),
      proposeDesign: (studyId: string, engine = "auto") => call<V1.DesignProposal>(`/api/v1/studies/${studyId}/design/propose?engine=${engine}`, {}),
      setDesign: (studyId: string, body: V1.StudyDesign) => call<V1.StudyDesign>(`/api/v1/studies/${studyId}/design`, body),
      createRun: (studyId: string, body: V1.RunCreate) => call<V1.SimulationRun>(`/api/v1/studies/${studyId}/runs`, body),
      resume: (studyId: string, engine: "auto" | "llm" | "rules" = "auto", seed = 7) =>
        call<V1.PipelineState>(`/api/v1/pipeline/${studyId}/resume`, { engine, seed }),
      run: (runId: string) => call<V1.SimulationRun>(`/api/v1/runs/${runId}`),
      cancel: (runId: string) => call<V1.SimulationRun>(`/api/v1/runs/${runId}/cancel`, {}),
      eventsUrl: (runId: string, after = -1) => `${baseUrl}/api/v1/runs/${runId}/events?after=${after}`,
      reportUrl: (reportId: string, format: "html" | "xlsx" | "pptx" = "html") =>
        `${baseUrl}/api/v1/reports/${reportId}/download?format=${format}`,
      // Run-picker ids are legacy ids; council, next test, futures and reports need the v1 run behind them.
      runForLegacy: (legacyId: number) => call<V1.SimulationRun>(`/api/v1/legacy-runs/${legacyId}/run`),
      council: (runId: string) => call<V1.CouncilReport>(`/api/v1/runs/${runId}/council`),
      nextTest: (runId: string) => call<V1.NextTestProposal>(`/api/v1/runs/${runId}/next-test`),
      approveNextTest: (runId: string, candidateId: string, engine: "auto" | "llm" | "rules" = "auto") =>
        call<V1.SimulationRun>(`/api/v1/runs/${runId}/next-test/approve`, { candidate_id: candidateId, engine }),
      futures: (runId: string, body: V1.FuturesRequest = {}) => call<Futures>(`/api/v1/runs/${runId}/futures`, body),
      createReport: (runId: string) => call<V1.Report>(`/api/v1/runs/${runId}/reports`, {}),
      trustCenter: () => call<TrustCenter>("/api/v1/trust/center"),
      // Collaboration and usage (M1-21)
      comments: (type: "study" | "run" | "report", id: string) =>
        call<V1.Comment[]>(`/api/v1/comments?resource_type=${type}&resource_id=${encodeURIComponent(id)}`),
      addComment: (body: V1.CommentCreate) => call<V1.Comment>("/api/v1/comments", body),
      resolveComment: (id: string) => call<V1.Comment>(`/api/v1/comments/${id}/resolve`, {}),
      shareReport: (reportId: string, expiresInDays = 7) => call<V1.ShareLinkInfo>(`/api/v1/reports/${reportId}/share`, { expires_in_days: expiresInDays }),
      usage: () => call<V1.Usage>("/api/v1/usage"),
      plans: () => call<V1.Plan[]>("/api/v1/plans"),
    },
    runStudy: (study: StudyInput) => {
      if (offline) throw new ApiError(0, "Backend offline: start the API to run a new study");
      return call<Run>("/api/study", study);
    },
  };
}

// Responses passed through from M3 (futures) and M2 (trust center); only the fields the app reads are typed.
export interface FutureRow {
  future: string; name: string; label: string; status: string; changed_assumptions: string[];
  stated_intent_pct: number; interest_pct: number; ci: [number, number]; vs_baseline?: Record<string, number> | null;
  top_objection?: string | null; magnitude?: number | string | null;
  sensitivity?: { points: { magnitude: number; stated_intent_pct: number }[]; unit: string; pts_per_unit: number | null; method: string };
}
export interface Futures {
  futures: FutureRow[]; label: string; disclaimer: string; baseline_stated_intent_pct: number;
  range_pts: [number, number] | null; most_harmful: string | null; most_helpful: string | null;
}
export interface TrustCenter {
  benchmark: { questions_total: number; questions_scorable: number; source: string; split_rule: string; tuning_rule: string };
  benchmark_results: {
    headline: { mean_absolute_error: number; within_tolerance: number; within_tolerance_share: number; worst_question: string; worst_error: number };
    questions: { key: string; question: string; response: string; observed: number; predicted: number; absolute_error: number;
      within_tolerance: boolean; tolerance: number; scored: boolean; reason: string | null }[];
  };
  confidence: { ceiling?: { cap: string; reasons: string[] }; rubric: { version: string; scoring: string } };
  bias_audit: { findings: { id: string; area: string; severity: string; status: string; finding: string; fix: string; owner: string }[]; open_findings: unknown[]; document: string };
  data_safety: { automated_passed: boolean; failed: unknown[]; not_run?: unknown[]; manual_outstanding: unknown[]; label: string };
  human_validation: { studies_recorded: number; state: string };
  calibration: { holdout_untouched: boolean };
  limitations: string[];
}

export type ApiClient = ReturnType<typeof createClient>;
export { demo as demoRun };
