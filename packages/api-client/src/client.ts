import demoFixture from "../fixtures/demo_run.json";
import type { Meta, Run, RunListItem, StudyInput } from "./types";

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
    runStudy: (study: StudyInput) => {
      if (offline) throw new ApiError(0, "Backend offline: start the API to run a new study");
      return call<Run>("/api/study", study);
    },
  };
}

export type ApiClient = ReturnType<typeof createClient>;
export { demo as demoRun };
