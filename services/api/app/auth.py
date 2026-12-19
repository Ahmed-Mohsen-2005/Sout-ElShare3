"""Authentication, roles and the current actor (task M1-20, blueprint 7.12, 14.1, 16.1).

SES_AUTH=on   every /api/v1 call needs a session (Authorization: Bearer <token> or the ses_session cookie);
              organisations see only their own studies, runs and reports
SES_AUTH=off  (default) every request acts as the demo organisation's owner, so the demo and the UI work
              without logging in; data is still stamped with that organisation

Passwords use scrypt (standard library); session tokens are random and stored only as SHA-256 hashes.
"""
import contextvars
import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass

DEFAULT_ORG, DEFAULT_USER, DEFAULT_WORKSPACE = "org-demo", "user-demo", "ws-demo"
ROLES = ["viewer", "analyst", "admin", "owner"]  # each role can do everything the roles before it can


def auth_enabled() -> bool:
    return os.environ.get("SES_AUTH", "off").lower() in ("on", "1", "true", "yes")


def public_demo() -> bool:
    """SES_PUBLIC_DEMO=1 on a public URL (issue #80): destructive and admin routes are closed while auth is off,
    run sizes are capped, LLM agents are off and run creation has an hourly quota per visitor. Default off."""
    return os.environ.get("SES_PUBLIC_DEMO", "off").lower() in ("on", "1", "true", "yes")


def session_hours() -> float:
    try:
        return float(os.environ.get("SES_SESSION_HOURS", "12"))
    except ValueError:
        return 12.0


def at_least(role: str, minimum: str) -> bool:
    return ROLES.index(role) >= ROLES.index(minimum)


@dataclass(frozen=True)
class Actor:
    user_id: str
    organization_id: str
    role: str
    via: str = "session"  # "session" | "demo" (auth off) | "system" (internal work with no request)


DEMO_ACTOR = Actor(DEFAULT_USER, DEFAULT_ORG, "owner", via="demo")
_current: contextvars.ContextVar[Actor | None] = contextvars.ContextVar("ses_actor", default=None)


def current_actor() -> Actor | None:
    return _current.get()


def set_actor(actor: Actor | None):
    return _current.set(actor)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or not stored.startswith("scrypt$"):
        return False
    _, salt, digest = stored.split("$")
    check = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1)
    return hmac.compare_digest(check.hex(), digest)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
