import demoFixture from "../fixtures/demo_run.json";
import creativeFixture from "../fixtures/creative_compare.json";
import type { CreativeCompareRequest, CreativeJob, Meta, Run, RunListEntry, RunListItem, RunRef, StudyInput, UploadInfo } from "./types";
import type * as V1 from "../../shared-types/index";

// Mode: "mock" serves the bundled cached run (no backend needed); "api" calls FastAPI;
// "auto" (default) tries the API and falls back to the fixture if it is unreachable.
export type ApiMode = "auto" | "api" | "mock";

/** Backend reachability: connecting (first check running), waking (a sleeping free host is starting),
 * online, offline (gave up, or no API behind this host). */
export type ApiStatus = "connecting" | "waking" | "online" | "offline";

export interface WarmupOptions {
  /** One /healthz attempt is aborted after this long. */
  attemptTimeoutMs?: number;
  /** The first attempt still unanswered after this long means the host is waking up (banner shown). */
  slowAfterMs?: number;
  /** Stop retrying and go offline after this long. */
  giveUpAfterMs?: number;
}

export interface ClientOptions {
  baseUrl?: string;
  mode?: ApiMode;
  warmup?: WarmupOptions;
  /** Serve Creative Studio from the bundled fixture (development until the creative API exists). Always on in mock mode. */
  creativeMock?: boolean;
  /** Serve a two-item run list built from the demo run (development until GET /api/v1/runs exists). */
  runsMock?: boolean;
}

const demo = demoFixture as unknown as Run;

export class ApiError extends Error {
  /** notApi: the answer did not come from the API (an HTML error page from a static host without the backend). */
  /** detail: the API's raw `detail` (a string, a guardrail object {message, guardrail}, or validation errors). */
  constructor(public status: number, message: string, public notApi = false, public detail?: unknown) {
    super(message);
  }
}

// FastAPI details: a string, an object with a message (guardrail refusals), or a list of validation errors.
function detailMessage(d: unknown): string | undefined {
  if (d == null) return undefined;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x) => (x && typeof x === "object" && "msg" in x ? String((x as { msg: unknown }).msg) : String(x))).join("; ");
  if (typeof d === "object" && "message" in d) return String((d as { message: unknown }).message);
  return JSON.stringify(d);
}

// Delays between /healthz attempts while a free host wakes up: 1, 2, 3, then every 5 s.
const RETRY_DELAYS_MS = [1000, 2000, 3000, 5000];
const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

export function createClient({ baseUrl = "", mode = "auto", warmup = {}, creativeMock = false, runsMock = false }: ClientOptions = {}) {
  const mockCreative = creativeMock || mode === "mock";
  const mockJobs = new Map<string, number>();  // fixture job id -> created at (ms)
  const { attemptTimeoutMs = 10_000, slowAfterMs = 2_500, giveUpAfterMs = 120_000 } = warmup;
  let status: ApiStatus = mode === "mock" ? "offline" : "connecting";
  let waitingSince: number | null = null;
  let warming: Promise<ApiStatus> | null = null;
  const listeners = new Set<(s: ApiStatus) => void>();

  function setStatus(s: ApiStatus) {
    if (s === status) return;
    status = s;
    if (s !== "waking") waitingSince = null;
    listeners.forEach((l) => l(s));
  }

  // One /healthz attempt: "ok", "noapi" (a static host answering 404/405: no backend here at all) or "fail".
  async function probe(): Promise<"ok" | "noapi" | "fail"> {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), attemptTimeoutMs);
    try {
      const r = await fetch(baseUrl + "/healthz", { signal: ctl.signal, cache: "no-store" });
      if (r.ok) return "ok";
      // Render answers 502/503 HTML while a service deploys or starts: keep waiting. A 404/405 means no API.
      return r.status === 404 || r.status === 405 ? "noapi" : "fail";
    } catch {
      return "fail";
    } finally {
      clearTimeout(timer);
    }
  }

  /** Check /healthz, retrying while a sleeping host starts. Concurrent calls share one warm-up. */
  function warmUp(): Promise<ApiStatus> {
    if (mode === "mock") return Promise.resolve<ApiStatus>("offline");
    if (warming) return warming;
    warming = (async () => {
      const start = Date.now();
      const wake = () => {
        if (status !== "waking") { waitingSince = start; setStatus("waking"); }
      };
      if (status !== "waking") setStatus("connecting");
      const slow = setTimeout(wake, slowAfterMs);
      try {
        for (let i = 0; ; i++) {
          const res = await probe();
          if (res === "ok") { setStatus("online"); return status; }
          if (res === "noapi") { setStatus("offline"); return status; }
          wake();
          const delay = RETRY_DELAYS_MS[Math.min(i, RETRY_DELAYS_MS.length - 1)];
          if (Date.now() - start + delay >= giveUpAfterMs) { setStatus("offline"); return status; }
          await sleep(delay);
        }
      } finally {
        clearTimeout(slow);
        warming = null;
      }
    })();
    return warming;
  }

  // Wait for a running warm-up (or start the first one) before talking to the API.
  const ready = (): Promise<ApiStatus> => (status === "connecting" || status === "waking" ? warmUp() : Promise.resolve(status));

  async function raw<T>(path: string, body?: unknown, method: "POST" | "PATCH" | "DELETE" = "POST"): Promise<T> {
    const r = await fetch(baseUrl + path, body === undefined ? (method === "DELETE" ? { method } : {}) : {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!r.ok) {
      let msg = r.statusText;
      let detail: unknown;
      const isJson = (r.headers.get("content-type") ?? "").includes("json");
      try { detail = (await r.json()).detail; msg = detailMessage(detail) ?? msg; } catch { /* not json */ }
      throw new ApiError(r.status, String(msg), !isJson && (r.status === 404 || r.status === 405), detail);
    }
    if (r.status === 204) return undefined as T;
    return r.json() as Promise<T>;
  }

  // Every request waits out a warm-up. A network failure while online means the host may have gone to sleep or
  // redeployed: warm up again; a read (no body) is retried once, a write is not (it may have run).
  async function call<T>(path: string, body?: unknown, method: "POST" | "PATCH" | "DELETE" = "POST"): Promise<T> {
    if ((await ready()) === "offline") throw new ApiError(0, "Backend offline: start the API and try again");
    try {
      return await raw<T>(path, body, method);
    } catch (e) {
      if (e instanceof ApiError) throw e;
      if (status === "online") setStatus("connecting");
      const s = await warmUp();
      if (body === undefined && method !== "DELETE" && s === "online") return raw<T>(path);
      throw e;
    }
  }

  // GETs fall back to the fixture in auto mode once the backend is offline; POSTs never fake a result.
  async function get<T>(path: string, fallback: () => T): Promise<T> {
    if ((await ready()) === "offline") {
      if (mode === "api") throw new ApiError(0, "Backend offline");
      return fallback();
    }
    try {
      return await call<T>(path);
    } catch (e) {
      // A static host without the API (e.g. a web-only deploy) answers /api/* with a 404 HTML page.
      // A real API 404 is JSON and still throws. Other failures (e.g. a 500 without CORS headers) fall back too.
      const noApi = e instanceof ApiError && (e.notApi || e.status === 0);
      if (mode === "auto" && (!(e instanceof ApiError) || noApi)) return fallback();
      throw e;
    }
  }

  // Before the v1 run list exists, /api/runs gives {id, created, title, run_id?}: map it to list entries.
  const fromLegacy = (rows: { id: number; created: number; title: string; run_id?: string | null }[]): RunListEntry[] =>
    [...rows].sort((a, b) => b.created - a.created || b.id - a.id).map((r) => {
      const at = new Date(r.created * 1000).toISOString();
      return { id: r.run_id ?? String(r.id), legacy_run_id: r.id, study_id: null, study_title: null, title: r.title, product: null,
        status: "completed", engine: null, sample_size: null, rounds: null, seed: null, scenario_ids: [], scenario_names: [],
        created_at: at, completed_at: at, error: null, simulated: true };
    });
  const mockRuns = (): RunListEntry[] => [0, 1].map((k) => ({
    id: `run-mock-${k + 1}`, legacy_run_id: null, study_id: null, study_title: `${demo.study.product} (sample ${k + 1})`,
    title: demo.variants.map((v) => v.brief.scenario_name).join(" vs "), product: demo.study.product, status: "completed",
    engine: demo.engine as RunListEntry["engine"], sample_size: demo.study.n, rounds: demo.study.rounds ?? null, seed: demo.study.seed,
    scenario_ids: demo.variants.map((v) => v.brief.scenario_id), scenario_names: demo.variants.map((v) => v.brief.scenario_name),
    created_at: new Date(Date.UTC(2026, 11, 10 - k)).toISOString(), completed_at: new Date(Date.UTC(2026, 11, 10 - k)).toISOString(),
    error: null, simulated: true,
  }));

  return {
    /** Compatibility: true once the client has given up on the backend (status "offline"). */
    get isOffline() { return status === "offline"; },
    /** Creative Studio answers from the bundled fixture (mock mode or the development switch). */
    get creativeMock() { return mockCreative; },
    get status() { return status; },
    /** When the current wake-up began (epoch ms), for the elapsed-time display; null unless waking. */
    get waitingSince() { return waitingSince; },
    onStatus(listener: (s: ApiStatus) => void): () => void {
      listeners.add(listener);
      return () => { listeners.delete(listener); };
    },
    warmUp,
    meta: () => get<Meta>("/api/meta", () => demo.meta as Meta),
    demo: () => get<Run>("/api/demo", () => demo),
    /** @deprecated Use runList(). */
    runs: () => get<RunListItem[]>("/api/runs", () => []),
    /** @deprecated Use runResult(ref). */
    run: (id: number) => get<Run>(`/api/runs/${id}`, () => demo),
    /** Saved runs, newest first: GET /api/v1/runs, or /api/runs on an older API. Offline: empty (cached demo). */
    runList: async (limit = 30): Promise<RunListEntry[]> => {
      if (runsMock || mode === "mock") return runsMock ? mockRuns() : [];
      if ((await ready()) === "offline") return [];
      try {
        return await call<RunListEntry[]>(`/api/v1/runs?limit=${limit}`);
      } catch (e) {
        if (e instanceof ApiError && (e.status === 404 || e.status === 405)) return fromLegacy(await get("/api/runs", () => []));
        if (mode === "auto" && (!(e instanceof ApiError) || e.status === 0)) return [];
        throw e;
      }
    },
    /** The legacy-shaped result of a run, by v1 id or legacy integer. Falls back to the cached run only when offline. */
    runResult: (ref: RunRef) => (runsMock && ref.startsWith("run-mock-") ? Promise.resolve(demo) : get<Run>(`/api/runs/${encodeURIComponent(ref)}`, () => demo)),
    reportUrl: (ref?: RunRef | number | null) => baseUrl + (ref != null ? `/api/runs/${encodeURIComponent(String(ref))}/report` : "/api/demo/report"),
    parseBrief: (text: string) => {
      if (status === "offline") throw new ApiError(0, "Backend offline: brief parsing needs the API");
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
      deleteStudy: (studyId: string) => call<void>(`/api/v1/studies/${studyId}`, undefined, "DELETE"),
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
      // Creative Studio: an asynchronous comparison job, polled until it completes or fails.
      creativeCompare: async (body: CreativeCompareRequest): Promise<CreativeJob> => {
        if (mockCreative) {
          void body;
          const id = `cr-mock-${mockJobs.size + 1}`;
          mockJobs.set(id, Date.now());
          return { ...(creativeFixture as unknown as CreativeJob), id, status: "queued", result: null, completed_at: null };  // fixture request: its text matches its numbers
        }
        return call<CreativeJob>("/api/v1/creative/compare", body);
      },
      creativeCompareJob: async (id: string): Promise<CreativeJob> => {
        if (mockCreative) {
          const t0 = mockJobs.get(id);
          if (t0 === undefined) throw new ApiError(404, "Unknown comparison job");
          const fx = creativeFixture as unknown as CreativeJob;
          return Date.now() - t0 < 1500 ? { ...fx, id, status: "running", result: null, completed_at: null } : { ...fx, id };
        }
        return call<CreativeJob>(`/api/v1/creative/compare/${id}`);
      },
      upload: async (file: Blob): Promise<UploadInfo> => {
        if ((await ready()) === "offline") throw new ApiError(0, "Backend offline: uploads need the API");
        const r = await fetch(baseUrl + "/api/v1/uploads", { method: "POST", headers: { "Content-Type": file.type }, body: file });
        if (!r.ok) {
          let msg = r.statusText;
          let detail: unknown;
          try { detail = (await r.json()).detail; msg = detailMessage(detail) ?? msg; } catch { /* not json */ }
          throw new ApiError(r.status, String(msg), false, detail);
        }
        return r.json() as Promise<UploadInfo>;
      },
      plans: () => call<V1.Plan[]>("/api/v1/plans"),
    },
    runStudy: (study: StudyInput) => {
      if (status === "offline") throw new ApiError(0, "Backend offline: start the API to run a new study");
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
