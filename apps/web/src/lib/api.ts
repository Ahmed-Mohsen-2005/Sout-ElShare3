"use client";
import { createClient, type ApiMode } from "@ses/api-client";

// Dev: Next on :3000 talks to FastAPI on :8000 (CORS is open). Served by the API: same origin.
function baseUrl() {
  if (process.env.NEXT_PUBLIC_API_BASE) return process.env.NEXT_PUBLIC_API_BASE;
  if (typeof window !== "undefined" && window.location.port === "3000") return "http://localhost:8000";
  return "";
}

export const api = createClient({
  baseUrl: baseUrl(),
  mode: (process.env.NEXT_PUBLIC_API_MODE as ApiMode) || "auto",
});
