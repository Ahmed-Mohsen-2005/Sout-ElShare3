# Hosting on Vercel (task M1-18)

One Vercel project serves both parts (Vercel *Services*, `vercel.json` at the repo root):

| Path | Service | What |
|---|---|---|
| `/api/*`, `/openapi.json`, `/docs`, `/healthz`, `/readyz` | `api` | FastAPI (`services.api.app.main:app`), Python 3.12, max duration 300 s |
| everything else | `web` | Next.js app in `apps/web` (static export) calling the API on the same origin |

## Deploy
1. **Database.** In the Vercel project, *Storage → Create → Neon (Postgres)* and connect it. Vercel then sets
   `DATABASE_URL` / `POSTGRES_URL`; the API accepts either (or `SES_DATABASE_URL`) and switches the
   `postgres://` scheme to the psycopg driver itself. Tables are created by the migrations on first request.
2. **Import the repository** (*Add New → Project → Import Git Repository*). Keep the root directory as the repo
   root; `vercel.json` defines the two services.
3. **Environment variables** (*Settings → Environment Variables*):

| Variable | Value | Why |
|---|---|---|
| `ANTHROPIC_API_KEY` | your key (optional) | live LLM agents; without it the rules engine runs |
| `SES_RATE_LIMIT_PER_MIN` | `30` | public demo: limit expensive calls per client |
| `SES_AUTH` | `off` for the judged demo | the web app has no login screen yet; `on` needs a session for every `/api/v1` call |

4. Deploy. Check `https://<project>.vercel.app/api/meta` and `/api/v1/population/coverage`; once #57 (M1-22) is merged, also `/healthz` and `/readyz` (`schema` must equal `head`).

## How the backend behaves on Vercel
- **Runs finish inside the request** (`SES_RUN_MODE=inline`, automatic when `VERCEL` is set): serverless
  functions are not guaranteed to keep working after the response. `POST /api/v1/studies/{id}/runs` returns the
  completed run; its events are stored, so the live view replays them. A run must finish within 300 s (Hobby):
  rules runs take seconds; keep LLM runs small (for example 50 agents, 2 scenarios).
- **Reports** are built from the run's stored result in PostgreSQL, so they work on any instance.
- **Local files are temporary** (`/tmp`): the legacy `/api/*` run list, uploaded images and, without a database
  URL, the whole database live there and disappear on a cold start. Set a database URL for anything real.
- **In memory per instance:** rate-limit counters and control-room playback sessions. Several instances can
  run at once, so limits are approximate and a playback session may need to be recreated.

## Not used on Vercel
`docker-compose.yml`, nginx and Redis are for self-hosting; Vercel provides HTTPS, the CDN and scaling.
