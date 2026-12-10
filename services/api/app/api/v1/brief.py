"""Brief endpoints (task M1-08): free text -> editable StudyBrief with missing information and contradictions."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from services.api.app import schemas as S
from services.api.app.db import models as M
from services.api.app.db import save
from services.orchestrator.brief import screened_brief
from services.orchestrator.design import propose
from services.simulation.simulate import llm_available

from .deps import MAX_N, must_get, now, session

router = APIRouter(tags=["brief and design"])


@router.post("/brief", response_model=S.BriefResult)
async def parse_brief(body: S.BriefRequest):
    """Screen and extract a brief without saving it (Research Studio preview). Blocked uses return 422 with reasons."""
    brief, usage = await screened_brief(body.text, use_llm=llm_available())
    return S.BriefResult(brief=brief, llm_usage={"calls": usage} if usage else None)


@router.post("/studies/{study_id}/brief", response_model=S.BriefResult)
async def set_brief(study_id: str, body: S.BriefRequest, s: Session = Depends(session)):
    """Extract a brief and store it on the study. A new brief withdraws any approval: the plan must be
    approved again, and approval stays blocked while missing_information is not empty."""
    study = must_get(s, S.Study, study_id)
    brief, usage = await screened_brief(body.text, use_llm=llm_available())
    update = {"brief": brief, "updated_at": now()}
    if study.design and study.status == "approved":
        update |= {"status": "designed", "design": study.design.model_copy(update={"approved_at": None, "approved_by": None})}
    save(s, study.model_copy(update=update))
    return S.BriefResult(brief=brief, llm_usage={"calls": usage} if usage else None)


def _measured_tokens(s):
    """(calls, input tokens, output tokens) over stored LLM runs that recorded tokens; None if none did."""
    row = s.execute(select(func.count(), func.sum(M.SimulationRun.cost["llm_calls"].as_integer()),
                           func.sum(M.SimulationRun.cost["input_tokens"].as_integer()),
                           func.sum(M.SimulationRun.cost["output_tokens"].as_integer()))
                    .where(M.SimulationRun.engine == "llm")).one()
    _, calls, tin, tout = row
    return (calls, tin, tout) if calls and tin else None


@router.post("/studies/{study_id}/design/propose", response_model=S.DesignProposal)
async def propose_design(study_id: str, engine: str = "auto", s: Session = Depends(session)):
    """Study Designer Agent: research questions, proposed hypotheses, scenarios, sample size, cost estimate and
    a plan preview. Nothing is saved."""
    study = must_get(s, S.Study, study_id)
    if study.brief is None:
        raise HTTPException(409, "Add a brief first (POST /studies/{id}/brief)")
    use_llm = llm_available()
    eng = "llm" if engine == "llm" or (engine == "auto" and use_llm) else "rules"
    design, scenarios, plan, warnings, usage = await propose(study.brief, engine=eng, rounds=3, max_n=MAX_N,
                                                            use_llm=use_llm, measured=_measured_tokens(s))
    return S.DesignProposal(design=design, proposed_scenarios=scenarios, plan_preview=plan, warnings=warnings, llm_usage=usage)
