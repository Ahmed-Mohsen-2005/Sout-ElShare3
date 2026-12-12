# apps/web: Sout El Share3 web app (M4)

Next.js 16 (App Router, static export), TypeScript, Tailwind 4, TanStack Query, Recharts, React Flow.
The only web app since M4-11 (`apps/web-vite` was retired). `npm run build` writes `apps/web/out`, which the API serves.

```bash
cd apps/web
npm ci
npm run dev          # http://localhost:3000, talks to the API on :8000
npm run build        # static site in apps/web/out
npm test             # unit tests (vitest): src/**/*.test.ts and tests/
```

Data: `@ses/api-client` (`packages/api-client`). With the API down, every screen falls back to the
cached demo run in `packages/api-client/fixtures/demo_run.json`, and the header says "offline".
Force a mode with `NEXT_PUBLIC_API_MODE=mock|api|auto`; point at another API with `NEXT_PUBLIC_API_BASE`.

Every number carries a provenance badge (published / derived / assumption / missing), and every
screen showing agents is labelled simulated.

## E2E tests (Playwright)

```bash
npm run build            # the API serves apps/web/out
npm run e2e              # starts the API on :8010 (rules engine, temp databases) and runs e2e/
```

`e2e/mobile.spec.ts` checks every page at 390 px and 360 px, English and Arabic, for horizontal overflow, and the mobile navigation drawer.
