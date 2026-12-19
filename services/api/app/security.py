"""Security baseline for the demo (task M1-19, blueprint 16.1): request size limit, rate limits on expensive
endpoints, security headers, configurable CORS. Settings come from the environment, never from code:

    SES_MAX_BODY_BYTES     largest accepted request body (default 2 MB; image uploads have their own limit)
    SES_RATE_LIMIT_PER_MIN requests per minute per client on expensive endpoints (default 0 = off; on in Docker)
    SES_CORS_ORIGINS       comma-separated allowed origins (default "*" for local development)

Public demo (issue #80), SES_PUBLIC_DEMO=1 on a public URL:
    - with SES_AUTH off, every DELETE under /api/ and the admin routes in PUBLIC_DEMO_DENY answer 403
      (code public_demo_read_only); with SES_AUTH=on the roles decide instead
    - SES_PUBLIC_DEMO_RUNS_PER_HOUR (default 20) creations per client per hour across CREATES (429 + Retry-After)
    - SES_RATE_LIMIT_PER_MIN defaults to 10 when unset
    - SES_TRUST_PROXY=1: the client is the first X-Forwarded-For address (only behind the host's own proxy;
      the header is client-controlled otherwise). Limits are in memory, per process.
    Caps on run size and the LLM gate live in api/v1/deps.py (demo_caps, engine_for).
"""
import logging
import os
import re
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from services.api.app.auth import auth_enabled, public_demo

log = logging.getLogger("ses")

EXPENSIVE = (  # (method, path prefix, path suffix): calls that run simulations or LLMs
    ("POST", "/api/study", ""), ("POST", "/api/brief", ""), ("POST", "/api/v1/brief", ""),
    ("POST", "/api/v1/pipeline", ""), ("POST", "/api/v1/studies/", "/runs"), ("POST", "/api/v1/studies/", "/brief"),
    ("POST", "/api/v1/studies/", "/design/propose"), ("POST", "/api/v1/runs/", "/retry"),
    ("POST", "/api/v1/runs/", "/next-test/approve"), ("POST", "/api/v1/uploads", ""),
)
PUBLIC_DEMO_DENY = [(m, re.compile(p, re.I)) for m, p in (  # closed on the public demo while SES_AUTH is off
    ("DELETE", r"/api/.*"),
    ("POST", r"/api/v1/privacy/purge"), ("POST", r"/api/v1/privacy/delete-organization-data"),
    ("PATCH", r"/api/v1/organization/settings"), ("PUT", r"/api/v1/organization/plan"),
    ("POST", r"/api/v1/organizations"), ("POST", r"/api/v1/workspaces"),
    ("GET", r"/api/v1/users"), ("POST", r"/api/v1/users"), ("GET", r"/api/v1/api-keys"), ("POST", r"/api/v1/api-keys"),
    ("GET", r"/api/v1/audit"), ("GET", r"/api/v1/abuse-reports"),
    ("POST", r"/api/v1/trust/evaluations"), ("POST", r"/api/v1/trust/evaluations/run"),
    ("POST", r"/api/v1/trust/sensitivity/run"), ("POST", r"/api/v1/trust/human-validation/studies"),
)]
CREATES = [(m, re.compile(p)) for m, p in (  # calls that start a simulation: hourly quota on the public demo
    ("POST", r"/api/v1/studies/[^/]+/runs"), ("POST", r"/api/v1/runs/[^/]+/retry"),
    ("POST", r"/api/v1/runs/[^/]+/next-test/approve"), ("POST", r"/api/v1/pipeline"),
    ("POST", r"/api/v1/pipeline/[^/]+/resume"), ("POST", r"/api/v1/creative/compare"), ("POST", r"/api/study"),
)]
READ_ONLY = {"detail": "Disabled on the public demo. Run the app locally, or enable SES_AUTH=on for administration.",
             "code": "public_demo_read_only"}
LEGACY_DATA = ("/api/study", "/api/runs", "/api/brief")  # unscoped legacy data; /api/meta and /api/demo stay open
HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
           "Referrer-Policy": "strict-origin-when-cross-origin"}


def _int_env(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class RateLimiter:
    """Sliding window (one minute by default) per client and endpoint group. In memory: one process, demo scale."""

    def __init__(self, per_window: int, window_s: float = 60, clock=time.monotonic):
        self.per_window, self.window_s, self.clock = per_window, window_s, clock
        self.hits: dict[str, deque] = defaultdict(deque)

    @property
    def per_minute(self) -> int:  # older name, kept for callers that read it
        return self.per_window

    def check(self, key: str, now: float | None = None) -> float:
        """0 if allowed, else seconds until the next request is allowed."""
        if self.per_window <= 0:
            return 0
        now = self.clock() if now is None else now
        q = self.hits[key]
        while q and now - q[0] >= self.window_s:
            q.popleft()
        if len(q) >= self.per_window:
            return max(0.0, self.window_s - (now - q[0]))
        q.append(now)
        return 0


def _norm(path: str) -> str:
    return path.rstrip("/") or "/"


def denied_on_public_demo(method: str, path: str) -> bool:
    p = _norm(path)
    return any(method == m and rx.fullmatch(p) for m, rx in PUBLIC_DEMO_DENY)


def is_create(method: str, path: str) -> bool:
    p = _norm(path)
    return any(method == m and rx.fullmatch(p) for m, rx in CREATES)


def client_ip(request: Request) -> str:
    """The socket address; the first X-Forwarded-For address only when SES_TRUST_PROXY=1 (the host's proxy sets it)."""
    if os.environ.get("SES_TRUST_PROXY", "").lower() in ("1", "on", "true", "yes"):
        fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if fwd:
            return fwd
    return request.client.host if request.client else "unknown"


def is_expensive(method: str, path: str) -> bool:
    return any(method == m and path.startswith(p) and path.endswith(s) and (s or path.rstrip("/") == p.rstrip("/"))
               for m, p, s in EXPENSIVE)


def install(app: FastAPI):
    origins = [o.strip() for o in os.environ.get("SES_CORS_ORIGINS", "*").split(",") if o.strip()]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
    app.state.rate_limiter = RateLimiter(_int_env("SES_RATE_LIMIT_PER_MIN", 0))
    app.state.demo_rate_limiter = RateLimiter(_int_env("SES_RATE_LIMIT_PER_MIN", 10))  # public demo default: 10/min
    app.state.create_limiter = RateLimiter(_int_env("SES_PUBLIC_DEMO_RUNS_PER_HOUR", 20), window_s=3600)
    max_body = _int_env("SES_MAX_BODY_BYTES", 2_000_000)

    def refuse(status, body, reason, method, path, headers=None):
        log.warning("public demo refused", extra={"fields": {"method": method, "path": path, "reason": reason}})
        return JSONResponse(body, status_code=status, headers={**HEADERS, **(headers or {})})

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path, method = request.url.path, request.method
        if auth_enabled() and path.startswith(LEGACY_DATA):  # no organisations in the legacy store (M1-20)
            return JSONResponse({"detail": "Legacy endpoints are disabled when SES_AUTH=on; use /api/v1"},
                                status_code=403, headers=HEADERS)
        demo = public_demo()
        if demo and not auth_enabled() and denied_on_public_demo(method, path):
            return refuse(403, READ_ONLY, "public_demo_read_only", method, path)
        if demo and is_create(method, path):
            wait = app.state.create_limiter.check(f"create:{client_ip(request)}")
            if wait:
                return refuse(429, {"detail": "Public demo limit: too many runs from your address this hour; try later",
                                    "code": "public_demo_quota"}, "public_demo_quota", method, path,
                              {"Retry-After": str(int(wait) + 1)})
        upload = path.startswith("/api/v1/uploads")
        length = request.headers.get("content-length")
        if not upload and length and length.isdigit() and int(length) > max_body:
            return JSONResponse({"detail": f"Request body larger than {max_body} bytes"}, status_code=413, headers=HEADERS)
        if is_expensive(method, path):
            limiter = app.state.demo_rate_limiter if demo else app.state.rate_limiter
            wait = limiter.check(f"{client_ip(request)}:{method}:{path.split('/')[3] if path.count('/') > 2 else path}")
            if wait:
                return JSONResponse({"detail": "Too many requests; try again shortly"}, status_code=429,
                                    headers={**HEADERS, "Retry-After": str(int(wait) + 1)})
        response = await call_next(request)
        for k, v in HEADERS.items():
            response.headers.setdefault(k, v)
        return response
