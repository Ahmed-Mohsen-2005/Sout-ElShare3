"""Production operations (task M1-22, blueprint 12.4, 16.1, 17.5): structured logs with request ids, error
handling that never leaks internals, health and readiness checks, and environment checks.

    SES_ENV         local (default) | staging | production
    SES_LOG_FORMAT  text (default) | json
    SENTRY_DSN      optional; errors are sent to Sentry when sentry_sdk is installed
"""
import json
import logging
import os
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

log = logging.getLogger("ses")


class JsonFormatter(logging.Formatter):
    def format(self, record):
        out = {"time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"), "level": record.levelname, "logger": record.name,
               "message": record.getMessage()}
        out.update(getattr(record, "fields", {}))
        if record.exc_info:
            out["exception"] = self.formatException(record.exc_info)
        return json.dumps(out, ensure_ascii=False, default=str)


def environment() -> str:
    return os.environ.get("SES_ENV", "local").lower()


def configure_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter() if os.environ.get("SES_LOG_FORMAT", "text").lower() == "json"
                         else logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    log.handlers[:] = [handler]
    log.setLevel(logging.INFO)
    log.propagate = False


def config_problems() -> list[str]:
    """Settings that are unsafe outside local development (release gates, blueprint 17.5)."""
    if environment() == "local":
        return []
    problems = []
    from services.api.app.auth import public_demo
    if os.environ.get("SES_AUTH", "off").lower() not in ("on", "1", "true", "yes") and not public_demo():
        # a public demo (SES_PUBLIC_DEMO=1) may run with auth off: its denylist closes admin and destructive routes
        problems.append("SES_AUTH must be on: without it every caller is the demo owner (or set SES_PUBLIC_DEMO=1)")
    if os.environ.get("SES_CORS_ORIGINS", "*").strip() in ("", "*"):
        problems.append("SES_CORS_ORIGINS must list the web app's origin, not '*'")
    if not os.environ.get("SES_DATABASE_URL", "").startswith("postgresql"):
        problems.append("SES_DATABASE_URL must point at PostgreSQL (SQLite is for laptops)")
    try:
        if int(os.environ.get("SES_RATE_LIMIT_PER_MIN", "0")) <= 0:
            problems.append("SES_RATE_LIMIT_PER_MIN must be set (e.g. 30)")
    except ValueError:
        problems.append("SES_RATE_LIMIT_PER_MIN must be a number")
    return problems


def check_config():
    """Refuse to start staging or production with unsafe settings."""
    problems = config_problems()
    if problems:
        raise RuntimeError(f"Unsafe settings for SES_ENV={environment()}: " + "; ".join(problems))


def _sentry():
    dsn = os.environ.get("SENTRY_DSN")
    if not dsn:
        return False
    try:
        import sentry_sdk
    except ImportError:
        log.warning("SENTRY_DSN is set but sentry_sdk is not installed; errors are only logged")
        return False
    sentry_sdk.init(dsn=dsn, environment=environment(), send_default_pii=False)
    return True


def install(app: FastAPI):
    configure_logging()
    check_config()
    sentry = _sentry()

    @app.middleware("http")
    async def request_log(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        request.state.request_id = rid
        t0 = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error", extra={"fields": {"request_id": rid, "method": request.method,
                                                                 "path": request.url.path}})
            if sentry:
                import sentry_sdk
                sentry_sdk.capture_exception()
            return JSONResponse({"detail": "Internal error", "request_id": rid}, status_code=500,
                                headers={"X-Request-ID": rid})
        response.headers["X-Request-ID"] = rid
        if not request.url.path.startswith(("/_next/", "/assets/")):
            try:  # the caller's organisation, once accounts (M1-20) exist
                from services.api.app.auth import current_actor
                a = current_actor()
            except ImportError:
                a = None
            log.info("request", extra={"fields": {
                "request_id": rid, "method": request.method, "path": request.url.path, "status": response.status_code,
                "ms": round((time.perf_counter() - t0) * 1000, 1), "org": a.organization_id if a else None}})
        return response

    @app.get("/healthz", include_in_schema=False)
    def healthz():
        """Liveness: the process answers."""
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    def readyz():
        """Readiness: the database answers and its schema is at the latest migration."""
        from alembic.runtime.migration import MigrationContext
        from alembic.script import ScriptDirectory
        from services.api.app.api.v1.deps import database
        from services.api.app.db.session import alembic_config
        try:
            db = database()
            with db.engine.connect() as conn:
                current = MigrationContext.configure(conn).get_current_revision()
            head = ScriptDirectory.from_config(alembic_config(db.url)).get_current_head()
        except Exception as e:
            log.warning("readiness check failed", extra={"fields": {"error": type(e).__name__}})
            return JSONResponse({"status": "unavailable", "database": "unreachable"}, status_code=503)
        ok = current == head
        return JSONResponse({"status": "ok" if ok else "migrating", "schema": current, "head": head,
                             "environment": environment()}, status_code=200 if ok else 503)
