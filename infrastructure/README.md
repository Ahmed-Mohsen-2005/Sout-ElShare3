# Infrastructure (owner M1)

## Local stack (M1-01)

```bash
cp .env.example .env            # optional: ANTHROPIC_API_KEY for live LLM agents
docker compose up --build
```

| Service | URL | What |
|---|---|---|
| web | http://localhost:8080 | Next.js app (`apps/web`, static export on nginx); `/api` is proxied to `api` |
| api | http://localhost:8000 | FastAPI (`/api/*`, `/api/v1/*`, `/docs`) and the legacy web-vite UI |
| db | internal | PostgreSQL 16, used through `SES_DATABASE_URL` by the v1 API (M1-03) |
| redis | internal | Reserved for the production job queue; the hackathon runner is in-process |

- Data: `docker compose down -v` deletes the database and the legacy run store volumes.
- Without Docker, nothing changes: `uvicorn services.api.app.main:app --port 8000` uses SQLite.
- Database migrations: `alembic -c infrastructure/migrations/alembic.ini upgrade head` (the API also migrates on first use).

## CI (M1-18)

`.github/workflows/ci.yml` runs on every push and pull request:

| Job | Checks |
|---|---|
| backend (Python 3.11 and 3.12) | lint for syntax errors and undefined names (ruff E9, F63, F7, F82), `pytest`, shared types up to date |
| postgres | migrations, demo import, `/api/v1` flow and orchestrator pipeline on PostgreSQL 16 (`services/api/tests/test_postgres.py`) |
| web | `next build` (apps/web) and the legacy web-vite build |
| docker | builds both images, starts the stack, smoke-tests the API, the web app and the `/api` proxy |

Run the PostgreSQL tests locally against a disposable database:
`SES_TEST_DATABASE_URL=postgresql+psycopg://ses:ses@localhost:5432/ses python -m pytest -q services/api/tests/test_postgres.py`

## Production operations (M1-22)

| Concern | How |
|---|---|
| Environments | `SES_ENV=local` (default), `staging` or `production`. Outside `local` the API **refuses to start** unless `SES_AUTH=on`, `SES_CORS_ORIGINS` lists the web origin, `SES_DATABASE_URL` is PostgreSQL and `SES_RATE_LIMIT_PER_MIN` is set. Overlay: `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d` |
| Structured logs | `SES_LOG_FORMAT=json`: one JSON line per request (request id, method, path, status, ms, organisation) and per error |
| Request tracing | Every response carries `X-Request-ID` (an incoming one is kept); errors log it, and the 500 body returns it without internals |
| Error monitoring | `SENTRY_DSN` sends errors to Sentry when `sentry_sdk` is installed (`send_default_pii=False`) |
| Health | `GET /healthz` (process up), `GET /readyz` (database reachable and schema at the latest migration; 503 otherwise) |
| Backups | `python -m services.api.app.db.backup backup <file>` / `restore <file>` (SQLite online backup; PostgreSQL `pg_dump -Fc` / `pg_restore --clean`, client tools must match the server major version). Restore is tested in CI. Schedule a daily backup and keep copies off the host |
| Retention | Run `purge_expired()` daily once M1-23 is merged |
| Scanning | CI `security` job: `pip-audit` fails on known-vulnerable Python dependencies; Trivy reports fixable HIGH/CRITICAL issues in the API image |
| TLS | Terminate HTTPS in front of the stack (e.g. Caddy or a cloud load balancer) and forward to `web:8080`; do not publish the API or database ports directly |
| Encryption at rest | Use a managed PostgreSQL with storage encryption, or an encrypted volume for `db-data` and `api-state` |
| Object storage | Not built yet: uploads and the legacy run store live on the `api-state` volume; move to S3-compatible storage before multi-instance deployment |

Release gates (blueprint 17.5) and where they are checked: traceability (provenance on every number; report claims from stored results), visible limitations (trust overview, report section 13), no leaks (org isolation M1-20, no internals in errors, secrets only from env), no silent method change (versions stored per run), claims within validation (confidence capped without a benchmark), honest failures (failed runs keep their error; unbuilt features return 501).
