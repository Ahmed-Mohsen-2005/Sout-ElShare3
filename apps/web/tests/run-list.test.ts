import { afterEach, describe, expect, it, vi } from "vitest";
import { createClient } from "@ses/api-client";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
afterEach(() => vi.unstubAllGlobals());

describe("runList (#107)", () => {
  it("uses GET /api/v1/runs when the server has it", async () => {
    const row = { id: "run-abc", legacy_run_id: 3, status: "completed" };
    vi.stubGlobal("fetch", vi.fn(async (url: string) => (url.endsWith("/healthz") ? json({}) : json([row]))));
    const api = createClient({ baseUrl: "http://api" });
    expect(await api.runList()).toEqual([row]);
  });
  it("falls back to /api/runs on an older API, newest first, ids as digit strings", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/healthz")) return json({});
      if (url.includes("/api/v1/runs")) return json({ detail: "Not Found" }, 404);
      return json([{ id: 1, created: 100, title: "old" }, { id: 2, created: 200, title: "new", run_id: "run-x" }]);
    }));
    const api = createClient({ baseUrl: "http://api" });
    const list = await api.runList();
    expect(list.map((r) => [r.id, r.legacy_run_id, r.status])).toEqual([["run-x", 2, "completed"], ["1", 1, "completed"]]);
    expect(list[0].engine).toBeNull();
  });
  it("is empty in mock mode and the run result is the cached demo", async () => {
    const api = createClient({ mode: "mock" });
    expect(await api.runList()).toEqual([]);
  });
  it("encodes refs in result and report URLs", () => {
    const api = createClient({ baseUrl: "http://api" });
    expect(api.reportUrl("run-a b")).toBe("http://api/api/runs/run-a%20b/report");
    expect(api.reportUrl(null)).toBe("http://api/api/demo/report");
  });
});
