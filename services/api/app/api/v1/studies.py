"""Studies, study design and approval, audience, scenarios, personas (blueprint 15.1)."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from services.api.app import schemas as S
from services.api.app.db import dataset_version, list_, save
from services.api.app.db import models as M
from services.population.data_sources import CATS

from services.api.app.auth import DEFAULT_ORG

from .deps import MAX_N, actor, audit, check_filters, demo_caps, must_get, new_id, now, session

router = APIRouter(tags=["studies"])


# ------------------------------------------------------------------ studies
@router.post("/studies", response_model=S.Study, status_code=201)
def create_study(body: S.StudyCreate, s: Session = Depends(session)):
    a, t = actor(), now()
    ws = body.workspace_id
    if ws is None:
        ws = s.scalar(select(M.Workspace.id).filter_by(organization_id=a.organization_id).order_by(M.Workspace.id))
    elif (row := s.get(M.Workspace, ws)) is None or row.organization_id != a.organization_id:
        raise HTTPException(404, f"Workspace '{ws}' not found")
    study = S.Study(id=new_id("st"), organization_id=a.organization_id, workspace_id=ws, created_by=a.user_id,
                    title=body.title, business_problem=body.business_problem, objective=body.objective,
                    brief=body.brief, created_at=t, updated_at=t)
    save(s, study)
    audit(s, "study.create", "study", study.id, title=body.title)
    return study


@router.get("/studies", response_model=list[S.Study])
def list_studies(workspace_id: str | None = None, s: Session = Depends(session)):
    """Study history of your organisation (optionally one workspace), newest first."""
    org = actor().organization_id
    q = select(M.Study.id).where(M.Study.organization_id == org)
    if org == DEFAULT_ORG:  # studies created before accounts existed belong to the demo organisation
        q = select(M.Study.id).where((M.Study.organization_id == org) | (M.Study.organization_id.is_(None)))
    if workspace_id:
        q = q.where(M.Study.workspace_id == workspace_id)
    return [must_get(s, S.Study, i) for i in s.scalars(q.order_by(M.Study.created_at.desc()))]


@router.get("/studies/{study_id}", response_model=S.Study)
def get_study(study_id: str, s: Session = Depends(session)):
    return must_get(s, S.Study, study_id)


@router.patch("/studies/{study_id}", response_model=S.Study)
def update_study(study_id: str, body: S.StudyUpdate, s: Session = Depends(session)):
    study = must_get(s, S.Study, study_id)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        return study
    update = {**changes, "updated_at": now()}
    if study.status == "approved" and study.design:  # an edited plan must be approved again (7.1)
        update["status"] = "designed"
        update["design"] = study.design.model_copy(update={"approved_at": None, "approved_by": None})
    study = S.Study.model_validate({**study.model_dump(), **update})  # validate nested objects (e.g. brief)
    save(s, study)
    audit(s, "study.update", "study", study_id, fields=sorted(changes))
    return study


@router.delete("/studies/{study_id}", status_code=204)
def delete_study(study_id: str, s: Session = Depends(session)):
    must_get(s, S.Study, study_id)  # 404 for another organisation's study
    s.delete(s.get(M.Study, study_id))
    audit(s, "study.delete", "study", study_id)
    return Response(status_code=204)


# ------------------------------------------------------------------ design and approval
@router.post("/studies/{study_id}/design", response_model=S.StudyDesign)
def set_design(study_id: str, body: S.StudyDesign, s: Session = Depends(session)):
    """Store the study plan (written or edited by the user; the Study Designer Agent is task M1-09).
    A new plan always needs approval."""
    study = must_get(s, S.Study, study_id)
    own = {x.id for x in list_(s, S.Scenario, study_id=study_id)}
    if unknown := [x for x in body.scenario_ids if x not in own]:
        raise HTTPException(422, f"Scenarios not in this study: {unknown}")
    design = body.model_copy(update={"approved_at": None, "approved_by": None})
    save(s, study.model_copy(update={"design": design, "status": "designed", "updated_at": now()}))
    return design


@router.get("/studies/{study_id}/design", response_model=S.StudyDesign)
def get_design(study_id: str, s: Session = Depends(session)):
    study = must_get(s, S.Study, study_id)
    if study.design is None:
        raise HTTPException(404, "No study design yet")
    return study.design


@router.post("/studies/{study_id}/approve", response_model=S.Study)
def approve(study_id: str, body: S.ApproveRequest = S.ApproveRequest(), s: Session = Depends(session)):
    """Human approval gate: no run starts before this (blueprint 7.1)."""
    study = must_get(s, S.Study, study_id)
    if study.design is None:
        raise HTTPException(409, "Add a study design before approving")
    if study.brief and study.brief.missing_information:
        raise HTTPException(409, f"Missing critical information: {study.brief.missing_information}")
    g = study.brief.guardrail if study.brief else None
    if g and g.requires_human_review and not body.review_acknowledged:
        raise HTTPException(409, {"message": "This brief was flagged for human review; approve with review_acknowledged=true "
                                             "after a person has reviewed it (blueprint 16.3)",
                                  "guardrail": g.model_dump(mode="json")})
    design = study.design.model_copy(update={"approved_at": now(), "approved_by": body.approved_by})
    study = study.model_copy(update={"design": design, "status": "approved", "updated_at": now()})
    save(s, study)
    audit(s, "study.approve", "study", study_id, review_acknowledged=body.review_acknowledged)
    return study


# ------------------------------------------------------------------ audience
@router.post("/studies/{study_id}/audience", response_model=S.AudienceDefinition, status_code=201)
def set_audience(study_id: str, body: S.AudienceCreate, s: Session = Depends(session)):
    must_get(s, S.Study, study_id)
    warnings = check_filters(body.filters)
    if body.target_sample_size > MAX_N:
        raise HTTPException(422, f"Sample size above {MAX_N}; raise SES_MAX_AGENTS to allow it")
    demo_caps(n=body.target_sample_size)
    aud = S.AudienceDefinition(
        id=new_id("aud"), study_id=study_id, name=body.name, filters=body.filters,
        source_versions={"data/processed": dataset_version()},
        weighting_method="aggregate calibrated selection: best of several candidate samples against published targets "
                         "(fallback until HIECS microdata weights, M2-04)",
        target_sample_size=body.target_sample_size, coverage_warnings=warnings)
    save(s, aud)
    return aud


def latest_audience(s, study_id):
    row = s.scalars(select(M.AudienceDefinition).filter_by(study_id=study_id).order_by(M.AudienceDefinition.id.desc())).first()
    return None if row is None else must_get(s, S.AudienceDefinition, row.id)


@router.get("/studies/{study_id}/audience", response_model=S.AudienceDefinition)
def get_audience(study_id: str, s: Session = Depends(session)):
    must_get(s, S.Study, study_id)
    aud = latest_audience(s, study_id)
    if aud is None:
        raise HTTPException(404, "No audience defined yet")
    return aud


# ------------------------------------------------------------------ scenarios
def study_scenarios(s, study_id) -> list[S.Scenario]:
    """Baseline first, then in creation order."""
    return sorted(list_(s, S.Scenario, study_id=study_id), key=lambda x: (not x.is_baseline, x.id))


@router.post("/studies/{study_id}/scenarios", response_model=S.Scenario, status_code=201)
def add_scenario(study_id: str, body: S.ScenarioCreate, s: Session = Depends(session)):
    must_get(s, S.Study, study_id)
    if body.offer.category not in CATS:
        raise HTTPException(422, f"Unknown category '{body.offer.category}'; see GET /api/meta")
    offer = body.offer
    if offer.list_price is not None:  # price after discount is computed, never typed in twice
        offer = offer.model_copy(update={"price": round(offer.list_price * (1 - offer.discount_pct / 100), 2)})
    existing = study_scenarios(s, study_id)
    base = existing[0] if existing else None
    changed = {} if base is None else {k: v for k, v in offer.model_dump().items() if v != base.offer.model_dump()[k]}
    sc = S.Scenario(id=new_id("sc"), study_id=study_id, name=body.name, is_baseline=base is None,
                    baseline_id=base.id if base else None, scenario_types=body.scenario_types, offer=offer,
                    changed_variables=changed, assumptions=body.assumptions, hypothetical=body.hypothetical)
    save(s, sc)
    return sc


@router.get("/studies/{study_id}/scenarios", response_model=list[S.Scenario])
def get_scenarios(study_id: str, s: Session = Depends(session)):
    must_get(s, S.Study, study_id)
    return study_scenarios(s, study_id)


# ------------------------------------------------------------------ personas
@router.get("/studies/{study_id}/personas", response_model=list[S.Persona])
def get_personas(study_id: str, s: Session = Depends(session)):
    """Personas of the study's latest run (empty before the first run)."""
    must_get(s, S.Study, study_id)
    row = s.scalars(select(M.SimulationRun).filter_by(study_id=study_id).order_by(M.SimulationRun.created_at.desc())).first()
    return [] if row is None else list_(s, S.Persona, run_id=row.id, order_by="id")
