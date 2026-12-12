"use client";
import { useSyncExternalStore } from "react";
import { createClient, type ApiMode, type ApiStatus } from "@ses/api-client";

// Dev: Next on :3000 talks to FastAPI on :8000 (CORS is open). Served by the API: same origin.
function baseUrl() {
  if (process.env.NEXT_PUBLIC_API_BASE) return process.env.NEXT_PUBLIC_API_BASE;
  if (typeof window !== "undefined" && window.location.port === "3000") return "http://localhost:8000";
  return "";
}

export const api = createClient({
  baseUrl: baseUrl(),
  mode: (process.env.NEXT_PUBLIC_API_MODE as ApiMode) || "auto",
  // Creative Studio from the bundled fixture until the creative comparison API is on the server.
  creativeMock: process.env.NEXT_PUBLIC_CREATIVE_MOCK === "1",
  // A sample run list until GET /api/v1/runs is on the server.
  runsMock: process.env.NEXT_PUBLIC_RUNS_MOCK === "1",
});

// Start the warm-up as soon as the app loads, before the first page query: a free Render host may be asleep.
if (typeof window !== "undefined") void api.warmUp();

/** The backend status (connecting, waking, online, offline), re-rendering on every change. */
export function useApiStatus(): ApiStatus {
  return useSyncExternalStore(api.onStatus, () => api.status, () => "connecting");
}
