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
