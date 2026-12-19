"""Security baseline for the demo (task M1-19, blueprint 16.1): request size limit, rate limits on expensive
endpoints, security headers, configurable CORS. Settings come from the environment, never from code:

    SES_MAX_BODY_BYTES     largest accepted request body (default 2 MB; image uploads have their own limit)
    SES_RATE_LIMIT_PER_MIN requests per minute per client on expensive endpoints (default 0 = off; on in Docker)
    SES_CORS_ORIGINS       comma-separated allowed origins (default "*" for local development)
"""
import os
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from services.api.app.auth import auth_enabled

EXPENSIVE = (  # (method, path prefix, path suffix): calls that run simulations or LLMs
    ("POST", "/api/study", ""), ("POST", "/api/brief", ""), ("POST", "/api/v1/brief", ""),
    ("POST", "/api/v1/pipeline", ""), ("POST", "/api/v1/studies/", "/runs"), ("POST", "/api/v1/studies/", "/brief"),
    ("POST", "/api/v1/studies/", "/design/propose"), ("POST", "/api/v1/runs/", "/retry"),
    ("POST", "/api/v1/runs/", "/next-test/approve"), ("POST", "/api/v1/uploads", ""),
    ("POST", "/api/v1/creative/compare", ""),
)
LEGACY_DATA = ("/api/study", "/api/runs", "/api/brief")  # unscoped legacy data; /api/meta and /api/demo stay open
HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
           "Referrer-Policy": "strict-origin-when-cross-origin"}


def _int_env(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class RateLimiter:
    """Sliding one-minute window per client and endpoint group. In memory: one process, demo scale."""

    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str, now: float | None = None) -> float:
        """0 if allowed, else seconds until the next request is allowed."""
        if self.per_minute <= 0:
            return 0
        now = time.monotonic() if now is None else now
        q = self.hits[key]
        while q and now - q[0] >= 60:
            q.popleft()
        if len(q) >= self.per_minute:
            return max(0.0, 60 - (now - q[0]))
        q.append(now)
        return 0


def is_expensive(method: str, path: str) -> bool:
    return any(method == m and path.startswith(p) and path.endswith(s) and (s or path.rstrip("/") == p.rstrip("/"))
               for m, p, s in EXPENSIVE)


def install(app: FastAPI):
    origins = [o.strip() for o in os.environ.get("SES_CORS_ORIGINS", "*").split(",") if o.strip()]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
    app.state.rate_limiter = RateLimiter(_int_env("SES_RATE_LIMIT_PER_MIN", 0))
    max_body = _int_env("SES_MAX_BODY_BYTES", 2_000_000)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path, method = request.url.path, request.method
        if auth_enabled() and path.startswith(LEGACY_DATA):  # no organisations in the legacy store (M1-20)
            return JSONResponse({"detail": "Legacy endpoints are disabled when SES_AUTH=on; use /api/v1"},
                                status_code=403, headers=HEADERS)
        upload = path.startswith("/api/v1/uploads")
        length = request.headers.get("content-length")
        if not upload and length and length.isdigit() and int(length) > max_body:
            return JSONResponse({"detail": f"Request body larger than {max_body} bytes"}, status_code=413, headers=HEADERS)
        if is_expensive(method, path):
            client = request.client.host if request.client else "unknown"
            wait = app.state.rate_limiter.check(f"{client}:{method}:{path.split('/')[3] if path.count('/') > 2 else path}")
            if wait:
                return JSONResponse({"detail": "Too many requests; try again shortly"}, status_code=429,
                                    headers={**HEADERS, "Retry-After": str(int(wait) + 1)})
        response = await call_next(request)
        for k, v in HEADERS.items():
            response.headers.setdefault(k, v)
        return response
