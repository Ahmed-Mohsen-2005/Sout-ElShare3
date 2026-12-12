# apps/web: Sout El Share3 web app (M4)

Next.js 16 (App Router, static export), TypeScript, Tailwind 4, TanStack Query, Recharts, React Flow.
The only web app since M4-11 (`apps/web-vite` was retired). `npm run build` writes `apps/web/out`, which the API serves.

```bash
cd apps/web
npm ci
npm run dev          # http://localhost:3000, talks to the API on :8000
npm run build        # static site in apps/web/out
npm test             # unit tests (vitest): src/**/*.test.ts and tests/
npm run lint         # ESLint (Next.js core-web-vitals + TypeScript + React hooks rules), eslint.config.mjs
npm run typecheck    # tsc --noEmit
```

Checks before every PR: `npm run lint`, `npm run typecheck`, `npm test`, `npm run i18n:check`, `npm run copy:check`.
Hook rules are errors. Do not silence them: the only `react-hooks` suppressions are mount-time reads of browser
storage or the URL (reading them while rendering would not match the static HTML), each with its reason on the line.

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

The smoke suite (#110):
- `e2e/seed.setup.ts` stores one demo run (sample brief, rules engine, seed 7) when the fresh database is empty; `e2e/global-setup.ts` deletes the temp databases first.
- `e2e/crawl.spec.ts`: 13 routes x English/Arabic x 1440/390 px on that run. `e2e/fixtures.ts` fails a visit on any console error, page error or HTTP error >= 400 from the app, unless `e2e/allowlist.ts` lists it with a reason.
- `e2e/flows.spec.ts`: Live Run idea to report, Decision Review, Parallel Egypt, Creative Studio (skipped until the server offers it) and the offline fallback.
- `e2e/reports.spec.ts`: the report frame has no script and Print / PDF prints it.
- `e2e/a11y.spec.ts` (#113): axe WCAG 2.1 AA scan of every route in both languages at 1440 and 390 px (fails on critical or serious findings), plus keyboard checks for tabs and the network agents table. Run it alone with `npx playwright test a11y.spec.ts`. Audit notes: `ACCESSIBILITY.md`.
- Failures keep a trace and screenshot; `npx playwright show-report` opens `playwright-report/`.

## Adding text (English and Arabic)
Every word a user sees goes through the message catalog, so the Arabic view never falls back to English.
1. Add the key to `src/lib/messages/en.ts` and the same key to `src/lib/messages/ar.ts`. TypeScript fails the build if a key is missing from either file, and `tr()` only accepts keys that exist.
2. In the component: `const tr = useT();` then `tr("bi.revenue")`, or with values `tr("live.reacted", { k: 3, n: 50 })` (the string holds `{k}/{n}`).
3. Format numbers, prices and dates with `src/lib/format.ts` (`fmtNum`, `fmtPct`, `fmtEGP`, `fmtDate`) so Arabic shows "جنيه" and Arabic dates.
4. Text that comes from data (scenario names, agent reasons, recommendations) is shown as is, with `dir="auto"` so mixed Arabic and English lines render the right way round.
5. Charts keep their axes left to right (`<div dir="ltr">` around the chart); only labels and tooltips are translated.
6. Run `npm run i18n:check` with the other checks (see the top of this file) before every PR. It scans every screen and component under `src/app` and `src/components` and fails on any hard-coded English. A line that must stay English on purpose takes an `i18n-ignore` comment; product names and formats go in `ALLOW` in `scripts/find-untranslated.mjs`.
7. Filter and count on stable values, never on translated labels: `src/lib/dims.ts` keeps the key (`urban`, `q3`, `internet_yes`) apart from the label, so switching language keeps filters and counts the same.

Arabic copy is Egyptian Arabic where the product speaks to people, and keeps the same provenance words everywhere (منشور، محسوب، افتراض، غير متاح).
