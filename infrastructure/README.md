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
