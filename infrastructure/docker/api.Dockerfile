# FastAPI app: API + the built web-vite UI (task M1-01). Build context: repo root.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
# psycopg: PostgreSQL driver for SES_DATABASE_URL=postgresql+psycopg://... (docker-compose)
RUN pip install -r requirements.txt "psycopg[binary]>=3.2"

COPY services ./services
COPY scripts ./scripts
COPY data/processed ./data/processed
COPY infrastructure ./infrastructure
COPY apps/web-vite/dist ./apps/web-vite/dist

RUN useradd --create-home --uid 10001 ses && mkdir -p /app/state && chown ses /app/state
USER ses
ENV SES_DB=/app/state/runs.sqlite

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/meta')" || exit 1
CMD ["uvicorn", "services.api.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
