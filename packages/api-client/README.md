# @ses/api-client (M4-02)

Typed client for the FastAPI service, with a mock mode backed by `fixtures/demo_run.json`
(a copy of `services/api/demo_run.json`, the cached rules-engine run; all simulated).

- `createClient({ baseUrl, mode })`, mode `auto` (API, fall back to fixture), `api` or `mock`.
- `src/types.ts` is hand-written against the current API and is **temporary**: once M1-02 lands,
  generate types from `/openapi.json` into `packages/shared-types` and re-export them here.

No npm workspace yet: `apps/web` imports this through a tsconfig path alias (`@ses/api-client`).
