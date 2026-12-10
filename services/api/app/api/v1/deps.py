"""Shared helpers for /api/v1: database session dependency, ids, lookups, audience-filter support."""
import os
import time
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException

from services.api.app import schemas as S
from services.api.app.db import Database, get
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


def must_get(s, schema, *pk, what=None):
    obj = get(s, schema, *pk)
    if obj is None:
        raise HTTPException(404, f"{what or schema.__name__} '{pk[-1]}' not found")
    return obj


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
