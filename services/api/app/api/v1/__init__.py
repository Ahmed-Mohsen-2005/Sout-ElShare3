"""Versioned API /api/v1 (task M1-04, blueprint 15.1). The legacy /api/* endpoints stay until web-vite retires."""
from fastapi import APIRouter

from . import uploads, brief, control, orchestrator, population, runs, studies, trust_reports

router = APIRouter(prefix="/api/v1")
for module in (uploads, orchestrator, brief, studies, population, runs, control, trust_reports):
    router.include_router(module.router)
