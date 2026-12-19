"""Versioned API /api/v1 (task M1-04, blueprint 15.1). The legacy /api/* endpoints stay while the web app still reads them."""
from fastapi import APIRouter, Depends

from . import accounts, collaboration, creative, privacy, uploads, brief, control, orchestrator, population, runs, studies, trust_reports
from .deps import bind_actor

router = APIRouter(prefix="/api/v1")
router.include_router(accounts.public)  # log in and sign up need no session
router.include_router(collaboration.public)  # shared report links work without an account
# every other endpoint knows who is calling (M1-20): 401 without a session when SES_AUTH=on, data scoped
# to the caller's organisation, viewers read-only
for module in (accounts, collaboration, privacy, uploads, orchestrator, brief, studies, population, runs, control, trust_reports,
               creative):
    router.include_router(module.router, dependencies=[Depends(bind_actor)])
