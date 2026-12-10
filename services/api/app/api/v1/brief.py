"""Brief endpoints (task M1-08): free text -> editable StudyBrief with missing information and contradictions."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from services.api.app import schemas as S
from services.api.app.db import save
from services.orchestrator.brief import extract_brief
from services.simulation.simulate import llm_available

from .deps import must_get, now, session

router = APIRouter(tags=["brief"])


@router.post("/brief", response_model=S.BriefResult)
async def parse_brief(body: S.BriefRequest):
    """Extract a brief without saving it (Research Studio preview)."""
    brief, usage = await extract_brief(body.text, use_llm=llm_available())
    return S.BriefResult(brief=brief, llm_usage=usage)


@router.post("/studies/{study_id}/brief", response_model=S.BriefResult)
async def set_brief(study_id: str, body: S.BriefRequest, s: Session = Depends(session)):
    """Extract a brief and store it on the study. A new brief withdraws any approval: the plan must be
    approved again, and approval stays blocked while missing_information is not empty."""
    study = must_get(s, S.Study, study_id)
    brief, usage = await extract_brief(body.text, use_llm=llm_available())
    update = {"brief": brief, "updated_at": now()}
    if study.design and study.status == "approved":
        update |= {"status": "designed", "design": study.design.model_copy(update={"approved_at": None, "approved_by": None})}
    save(s, study.model_copy(update=update))
    return S.BriefResult(brief=brief, llm_usage=usage)
