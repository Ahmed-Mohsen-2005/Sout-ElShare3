# apps/web: Sout El Share3 web app (M4)

Next.js 16 (App Router, static export), TypeScript, Tailwind 4, TanStack Query, Recharts, React Flow.
Replaces `apps/web-vite` once it reaches parity (M4-11). Until then the API keeps serving web-vite.

```bash
cd apps/web
npm ci
npm run dev          # http://localhost:3000, talks to the API on :8000
npm run build        # static site in apps/web/out
```

Data: `@ses/api-client` (`packages/api-client`). With the API down, every screen falls back to the
cached demo run in `packages/api-client/fixtures/demo_run.json`, and the header says "offline".
Force a mode with `NEXT_PUBLIC_API_MODE=mock|api|auto`; point at another API with `NEXT_PUBLIC_API_BASE`.

Every number carries a provenance badge (published / derived / assumption / missing), and every
screen showing agents is labelled simulated.
