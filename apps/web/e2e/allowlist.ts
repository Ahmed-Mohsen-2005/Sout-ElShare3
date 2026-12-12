// HTTP errors the crawl accepts. Each entry needs a URL pattern, the status and a written reason, and a reviewer's OK.
export type Allowed = { url: RegExp; status: number; reason: string };

export const ALLOWED: Allowed[] = [
  {
    url: /\/api\/v1\/runs\?limit=/,
    status: 404,
    reason: "GET /api/v1/runs is not on the API yet (M1, see #107). The client falls back to /api/runs, so the page works.",
  },
];

export const isAllowed = (url: string, status: number) => ALLOWED.some((a) => a.status === status && a.url.test(url));
