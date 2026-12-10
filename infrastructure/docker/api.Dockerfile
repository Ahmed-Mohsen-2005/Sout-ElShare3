# FastAPI app serving the API and the Next.js web app (tasks M1-01, issue #28). Build context: repo root.
FROM node:20-alpine AS web
WORKDIR /repo
COPY packages ./packages
COPY apps/web/package.json apps/web/package-lock.json ./apps/web/
RUN cd apps/web && npm ci
COPY apps/web ./apps/web
RUN cd apps/web && npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
# psycopg: PostgreSQL driver for SES_DATABASE_URL=postgresql+psycopg://... (docker-compose)
RUN pip install -r requirements.txt "psycopg[binary]>=3.2"

COPY services ./services
COPY scripts ./scripts
COPY data/processed ./data/processed
COPY data/registry.yaml ./data/registry.yaml
COPY infrastructure ./infrastructure
# the data-safety checks of the Trust Center (M2-19) read the repository's ignore rules
COPY .gitignore ./.gitignore
COPY --from=web /repo/apps/web/out ./apps/web/out

RUN useradd --create-home --uid 10001 ses && mkdir -p /app/state && chown ses /app/state
USER ses
ENV SES_DB=/app/state/runs.sqlite

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/meta')" || exit 1
CMD ["uvicorn", "services.api.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
