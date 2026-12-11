import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createClient, type ApiStatus } from "@ses/api-client";

// Warm-up of a sleeping free backend (#114): fake timers and a mocked fetch.
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
const html = (status: number) => new Response("<html>Service unavailable</html>", { status, headers: { "content-type": "text/html" } });

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  vi.useFakeTimers();
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

// A fetch that answers after `ms` (or rejects when the abort signal fires first).
const delayed = (ms: number, res: () => Response) => (_url: string, init?: RequestInit) =>
  new Promise<Response>((resolve, reject) => {
    const id = setTimeout(() => resolve(res()), ms);
    init?.signal?.addEventListener("abort", () => { clearTimeout(id); reject(new DOMException("aborted", "AbortError")); });
  });

describe("api client warm-up", () => {
  it("goes connecting -> online on a fast /healthz with no waking state", async () => {
    fetchMock.mockImplementation(async (url: string) => (url.endsWith("/healthz") ? json({ status: "ok" }) : json({ ok: 1 })));
    const api = createClient({ baseUrl: "http://api" });
    const seen: ApiStatus[] = [];
    api.onStatus((s) => seen.push(s));
    expect(api.status).toBe("connecting");
    await expect(api.warmUp()).resolves.toBe("online");
    expect(seen).toEqual(["online"]);
    expect(api.isOffline).toBe(false);
  });

  it("shows waking on a slow first answer, then online; GETs wait instead of falling back", async () => {
    let healthCalls = 0;
    fetchMock.mockImplementation((url: string, init?: RequestInit) => {
      if (url.endsWith("/healthz")) {
        healthCalls++;
        return healthCalls === 1 ? delayed(4000, () => json({}))(url, init) : Promise.resolve(json({}));
      }
      return Promise.resolve(json({ engine: "rules", live: true }));
    });
    const api = createClient({ baseUrl: "http://api" });
    const metaP = api.meta();
    await vi.advanceTimersByTimeAsync(2600);
    expect(api.status).toBe("waking");
    expect(api.waitingSince).not.toBeNull();
    expect(api.isOffline).toBe(false);
    await vi.advanceTimersByTimeAsync(2000);
    expect(api.status).toBe("online");
    await expect(metaP).resolves.toEqual({ engine: "rules", live: true });
  });

  it("keeps waking through 503 HTML pages and network errors, then comes online", async () => {
    let n = 0;
    fetchMock.mockImplementation(async (url: string) => {
      if (!url.endsWith("/healthz")) return json({});
      n++;
      if (n === 1) return html(503);
      if (n === 2) throw new TypeError("Failed to fetch");
      return json({});
    });
    const api = createClient({ baseUrl: "http://api" });
    const p = api.warmUp();
    await vi.advanceTimersByTimeAsync(0);
    expect(api.status).toBe("waking");
    await vi.advanceTimersByTimeAsync(1000 + 2000);
    await expect(p).resolves.toBe("online");
    expect(n).toBe(3);
  });

  it("gives up after giveUpAfterMs: offline, GETs use the cached run, writes throw", async () => {
    fetchMock.mockImplementation(async () => { throw new TypeError("Failed to fetch"); });
    const api = createClient({ baseUrl: "http://api", warmup: { giveUpAfterMs: 20_000 } });
    const metaP = api.meta();
    await vi.advanceTimersByTimeAsync(25_000);
    expect(api.status).toBe("offline");
    expect(api.isOffline).toBe(true);
    const meta = await metaP;
    expect(meta).toBeTruthy();
    await expect(api.v1.createReport("r1")).rejects.toMatchObject({ status: 0 });
  });

  it("shares one warm-up between concurrent calls", async () => {
    fetchMock.mockImplementation(async () => json({}));
    const api = createClient({ baseUrl: "http://api" });
    const a = api.warmUp();
    const b = api.warmUp();
    expect(a).toBe(b);
    await a;
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("a network failure while online starts a new warm-up and retries the read once", async () => {
    let up = true;
    let runCalls = 0;
    fetchMock.mockImplementation(async (url: string) => {
      if (url.endsWith("/healthz")) {
        if (up) return json({});
        throw new TypeError("Failed to fetch");
      }
      runCalls++;
      if (runCalls === 1) { up = false; setTimeout(() => { up = true; }, 2500); throw new TypeError("Failed to fetch"); }
      return json([{ id: 1 }]);
    });
    const api = createClient({ baseUrl: "http://api" });
    await api.warmUp();
    const p = api.runs();
    await vi.advanceTimersByTimeAsync(1);
    expect(api.status === "connecting" || api.status === "waking").toBe(true);
    await vi.advanceTimersByTimeAsync(10_000);
    await expect(p).resolves.toEqual([{ id: 1 }]);
    expect(api.status).toBe("online");
  });

  it("a static host without the API (404 on /healthz) is offline at once, with no waking", async () => {
    fetchMock.mockImplementation(async () => html(404));
    const api = createClient({ baseUrl: "" });
    const seen: ApiStatus[] = [];
    api.onStatus((s) => seen.push(s));
    await expect(api.warmUp()).resolves.toBe("offline");
    expect(seen).toEqual(["offline"]);
  });

  it("mock mode never warms up", async () => {
    const api = createClient({ mode: "mock" });
    expect(api.status).toBe("offline");
    await expect(api.warmUp()).resolves.toBe("offline");
    await api.meta();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("api mode warms up but never falls back to the fixture", async () => {
    fetchMock.mockImplementation(async () => html(404));
    const api = createClient({ baseUrl: "", mode: "api" });
    await expect(api.meta()).rejects.toMatchObject({ status: 0 });
  });
});
