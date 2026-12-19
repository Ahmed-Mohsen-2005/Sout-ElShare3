"""Shared helpers for /api/v1: database session dependency, ids, lookups (scoped to the caller's organisation),
the current actor, audit events, audience-filter support."""
import os
import time
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, Request

from services.api.app import schemas as S
from services.api.app.auth import (DEFAULT_ORG, DEFAULT_USER, DEFAULT_WORKSPACE, DEMO_ACTOR, Actor, auth_enabled,
                                   current_actor, set_actor, token_hash)
from services.api.app.db import Database, get, save
from services.api.app.db import models as M
from services.population.data_sources import GOVS, NATIONAL

MAX_N = int(os.environ.get("SES_MAX_AGENTS", "1000"))
SUPPORTED_FILTERS = ["governorate", "area"]  # what the aggregate-based population engine can apply today

_db: Database | None = None


def database() -> Database:
    """Migrated on first use (SES_DATABASE_URL, default sqlite ses.sqlite)."""
    global _db
    if _db is None:
        _db = Database().migrate()
        from .runner import recover_interrupted  # runs a stopped server left behind
        recover_interrupted(_db)
    return _db


def set_database(db: Database | None):
    """Use another database (tests). None goes back to the environment default on next use."""
    global _db
    _db = db


def session():
    with database().session() as s:
        yield s


def new_id(prefix: str) -> str:
    """Sortable by creation time: prefix-<ms in hex>-<random>."""
    return f"{prefix}-{int(time.time() * 1000):x}-{uuid.uuid4().hex[:6]}"


def now() -> datetime:
    return datetime.now(timezone.utc)


def owner_org(s, schema, obj) -> str:
    """Organisation that owns a study, run or report (rows created before M1-20 belong to the demo organisation)."""
    if schema is S.Report:
        obj = get(s, S.SimulationRun, obj.run_id)
        schema = S.SimulationRun
    if schema is S.SimulationRun:
        if obj is None or not obj.study_id:
            return DEFAULT_ORG
        row = s.get(M.Study, obj.study_id)
        return (row.organization_id if row else None) or DEFAULT_ORG
    return getattr(obj, "organization_id", None) or DEFAULT_ORG


def visible(s, schema, obj) -> bool:
    actor = current_actor()
    if actor is None or actor.via == "system" or schema not in (S.Study, S.SimulationRun, S.Report):
        return True
    return owner_org(s, schema, obj) == actor.organization_id


def must_get(s, schema, *pk, what=None):
    """Lookup by primary key; another organisation's study, run or report is reported as not found."""
    obj = get(s, schema, *pk)
    if obj is None or not visible(s, schema, obj):
        raise HTTPException(404, f"{what or schema.__name__} '{pk[-1]}' not found")
    return obj


def actor() -> Actor:
    return current_actor() or DEMO_ACTOR


def audit(s, action: str, resource_type: str, resource_id: str, **metadata):
    """Append an audit event for the current actor (blueprint 14.1 AuditEvent)."""
    a = actor()
    save(s, S.AuditEvent(id=new_id("ev"), organization_id=a.organization_id, user_id=a.user_id, action=action,
                         resource_type=resource_type, resource_id=resource_id, timestamp=now(), metadata=metadata))


def ensure_demo_org(db: Database):
    """The organisation, owner and workspace every request uses when SES_AUTH is off."""
    with db.session() as s:
        if s.get(M.Organization, DEFAULT_ORG) is None:
            t = now()
            s.add(M.Organization(id=DEFAULT_ORG, name="Demo organisation", plan="hackathon", created_at=t))
            s.flush()
            s.add(M.User(id=DEFAULT_USER, organization_id=DEFAULT_ORG, email="demo@sout-elshare3.local",
                         display_name="Demo user", role="owner", created_at=t))
            s.add(M.Workspace(id=DEFAULT_WORKSPACE, organization_id=DEFAULT_ORG, name="Demo workspace", created_at=t))


def actor_from_token(db: Database, token: str | None) -> Actor | None:
    if not token:
        return None
    with db.session() as s:
        row = s.get(M.SessionRow, token_hash(token))
        if row is None:
            return None
        expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
        if expires <= now():
            s.delete(row)
            return None
        user = s.get(M.User, row.user_id)
        return Actor(user.id, user.organization_id, user.role) if user else None


API_KEY_PREFIX = "ses_key_"


def actor_from_api_key(db: Database, key: str | None) -> Actor | None:
    if not key or not key.startswith(API_KEY_PREFIX):
        return None
    with db.session() as s:
        row = s.query(M.ApiKey).filter_by(key_hash=token_hash(key)).first()
        if row is None or row.revoked_at is not None:
            return None
        row.last_used_at = now()
        return Actor(f"apikey:{row.id}", row.organization_id, row.role, via="api_key")


def request_token(request: Request) -> str | None:
    if request.headers.get("x-api-key"):
        return request.headers["x-api-key"].strip()
    h = request.headers.get("authorization", "")
    if h.lower().startswith("bearer "):
        return h[7:].strip()
    return request.cookies.get("ses_session")


SAFE = ("GET", "HEAD", "OPTIONS")


async def bind_actor(request: Request) -> Actor:
    """Router-level dependency: who is calling. 401 without a valid session when SES_AUTH=on; viewers are
    read-only (403 on any write)."""
    db = database()
    if auth_enabled():
        token = request_token(request)
        a = actor_from_api_key(db, token) or actor_from_token(db, token)
        if a is None:
            raise HTTPException(401, "Log in first: POST /api/v1/auth/session", headers={"WWW-Authenticate": "Bearer"})
    else:
        ensure_demo_org(db)
        a = DEMO_ACTOR
    if request.method not in SAFE and a.role == "viewer":
        raise HTTPException(403, "Viewers can read but not change anything")
    set_actor(a)
    return a


def require_role(minimum: str):
    from services.api.app.auth import at_least

    def check():
        a = actor()
        if not at_least(a.role, minimum):
            raise HTTPException(403, f"Needs the {minimum} role or higher")
        return a
    return check


def check_filters(f: S.AudienceFilters) -> list[str]:
    """Reject filters the population engine cannot apply (never approximate them). Returns coverage warnings."""
    unsupported = [k for k, v in f.model_dump().items() if k not in SUPPORTED_FILTERS and v not in (None, [])]
    if unsupported:
        raise HTTPException(422, "The population engine is built from published aggregates and can filter by "
                                 f"{' and '.join(SUPPORTED_FILTERS)} only. Not supported until microdata sampling "
                                 f"(tasks M2-04, M2-05): {', '.join(unsupported)}")
    if f.governorate != NATIONAL and f.governorate not in GOVS:
        raise HTTPException(422, f"Unknown governorate '{f.governorate}'")
    warnings = []
    if f.governorate != NATIONAL:
        warnings.append("Sample selection is calibrated against national targets (HIECS, Arab Barometer), "
                        "also for a single governorate; governorate-level targets are not loaded.")
    return warnings


# ------------------------------------------------------------------ organisation privacy controls (M1-23)
def org_settings(s=None) -> S.OrgSettings:
    def read(sess):
        row = sess.get(M.OrganizationSettings, actor().organization_id)
        return S.OrgSettings() if row is None else S.OrgSettings(
            retention_days=row.retention_days, allow_llm_agents=row.allow_llm_agents, allow_uploads=row.allow_uploads)
    if s is not None:
        return read(s)
    with database().session() as sess:
        return read(sess)


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def demo_limits() -> dict:
    """Public-demo caps (issue #80), from the environment; shown in /api/meta so the UI can explain them."""
    return {"max_n": _env_int("SES_PUBLIC_DEMO_MAX_N", 200), "max_rounds": _env_int("SES_PUBLIC_DEMO_MAX_ROUNDS", 3),
            "max_repeats": _env_int("SES_PUBLIC_DEMO_MAX_REPEATS", 3),
            "max_creatives": _env_int("SES_PUBLIC_DEMO_MAX_CREATIVES", 4), "llm_allowed": demo_llm_allowed(),
            "runs_per_hour": _env_int("SES_PUBLIC_DEMO_RUNS_PER_HOUR", 20)}


def demo_llm_allowed() -> bool:
    return os.environ.get("SES_PUBLIC_DEMO_ALLOW_LLM", "off").lower() in ("on", "1", "true", "yes")


def demo_caps(n=None, rounds=None, repeats=None, creatives=None):
    """On the public demo (also with auth on), refuse run sizes above the caps with a 422 that names the cap."""
    from services.api.app.auth import public_demo
    if not public_demo():
        return
    lim = demo_limits()
    for value, key, label in ((n, "max_n", "sample size"), (rounds, "max_rounds", "rounds"),
                              (repeats, "max_repeats", "repeats"), (creatives, "max_creatives", "creatives")):
        if value is not None and value > lim[key]:
            raise HTTPException(422, f"Public demo limit: {label} <= {lim[key]} (got {value})")


def llm_allowed() -> bool:
    """LLM credentials exist, the caller's organisation allows sending study text to an LLM provider, and this is
    not a public demo with LLM agents off."""
    from services.api.app.auth import public_demo
    from services.simulation.simulate import llm_available
    if public_demo() and not demo_llm_allowed():
        return False
    return llm_available() and org_settings().allow_llm_agents


def engine_for(requested: str) -> str:
    """The run engine the organisation permits: with LLM agents off, 'auto' becomes 'rules' and 'llm' is refused.
    The public demo turns LLM agents off the same way unless SES_PUBLIC_DEMO_ALLOW_LLM=1."""
    from services.api.app.auth import public_demo
    if public_demo() and not demo_llm_allowed():
        if requested == "llm":
            raise HTTPException(403, "LLM agents are off on the public demo")
        return "rules"
    if org_settings().allow_llm_agents:
        return requested
    if requested == "llm":
        raise HTTPException(403, "Your organisation does not allow LLM agents (organisation settings)")
    return "rules"
