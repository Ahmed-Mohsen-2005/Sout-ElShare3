"""Privacy workflows (task M1-23, blueprint 16.2, 16.3): organisation settings (retention, LLM use, uploads),
retention purge, deletion of an organisation's study data and of users, abuse reports."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from services.api.app import schemas as S
from services.api.app.db import Database, list_, save
from services.api.app.db import models as M

from .deps import actor, audit, must_get, new_id, now, org_settings, require_role, session

router = APIRouter(tags=["privacy"])


@router.get("/organization/settings", response_model=S.OrgSettings)
def get_settings(s: Session = Depends(session)):
    return org_settings(s)


@router.patch("/organization/settings", response_model=S.OrgSettings, dependencies=[Depends(require_role("admin"))])
def update_settings(body: S.OrgSettingsUpdate, s: Session = Depends(session)):
    org = actor().organization_id
    row = s.get(M.OrganizationSettings, org) or M.OrganizationSettings(organization_id=org, allow_llm_agents=True,
                                                                       allow_uploads=True, updated_at=now())
    changes = body.model_dump(exclude_unset=True, exclude={"clear_retention"})
    for k, v in changes.items():
        if v is not None:
            setattr(row, k, v)
    if body.clear_retention:
        row.retention_days = None
    row.updated_at = now()
    s.merge(row)
    s.flush()
    audit(s, "settings.update", "organization", org, **{k: v for k, v in changes.items() if v is not None},
          clear_retention=body.clear_retention)
    return org_settings(s)


def _org_study_ids(s, org: str):
    from services.api.app.auth import DEFAULT_ORG
    q = M.Study.organization_id == org
    if org == DEFAULT_ORG:
        q = q | M.Study.organization_id.is_(None)
    return list(s.scalars(select(M.Study.id).where(q)))


def purge_org(s, org: str, days: int | None) -> S.PurgeResult:
    """Delete the organisation's runs older than its retention period (reactions, events and reports cascade)."""
    if not days:
        return S.PurgeResult(retention_days=None, cutoff=None, runs_deleted=0)
    cutoff = now() - timedelta(days=days)
    rows = s.scalars(select(M.SimulationRun).where(M.SimulationRun.study_id.in_(_org_study_ids(s, org)))
                     .where(M.SimulationRun.created_at < cutoff)).all()
    for r in rows:
        s.delete(r)
    return S.PurgeResult(retention_days=days, cutoff=cutoff, runs_deleted=len(rows))


def purge_expired(db: Database) -> int:
    """Apply every organisation's retention period (for a scheduled job, e.g. daily cron). Returns runs deleted."""
    total = 0
    with db.session() as s:
        for row in s.scalars(select(M.OrganizationSettings).where(M.OrganizationSettings.retention_days.is_not(None))).all():
            total += purge_org(s, row.organization_id, row.retention_days).runs_deleted
    return total


@router.post("/privacy/purge", response_model=S.PurgeResult, dependencies=[Depends(require_role("admin"))])
def purge(s: Session = Depends(session)):
    """Apply your organisation's retention period now."""
    res = purge_org(s, actor().organization_id, org_settings(s).retention_days)
    audit(s, "privacy.purge", "organization", actor().organization_id, runs_deleted=res.runs_deleted)
    return res


@router.post("/privacy/delete-organization-data", response_model=S.DeletionResult,
             dependencies=[Depends(require_role("owner"))])
def delete_org_data(body: S.DeleteOrgData, s: Session = Depends(session)):
    """Delete every study (with its runs, personas, reactions, reports and pipeline state) and saved audience of
    your organisation. The organisation, its members and the audit log are kept."""
    org = must_get(s, S.Organization, actor().organization_id)
    if body.confirm != org.name:
        raise HTTPException(422, "Type the organisation's name exactly to confirm")
    ids = _org_study_ids(s, org.id)
    runs = s.scalar(select(func.count()).select_from(M.SimulationRun).where(M.SimulationRun.study_id.in_(ids))) or 0
    for sid in ids:
        s.delete(s.get(M.Study, sid))
    auds = s.scalars(select(M.SavedAudience).filter_by(organization_id=org.id)).all()
    for a in auds:
        s.delete(a)
    s.flush()
    audit(s, "privacy.delete_organization_data", "organization", org.id, studies=len(ids), runs=runs)
    return S.DeletionResult(studies_deleted=len(ids), runs_deleted=runs, saved_audiences_deleted=len(auds),
                            kept=["organization", "members", "audit log", "uploaded images (not organisation-scoped)"])


@router.delete("/users/{user_id}", status_code=204, dependencies=[Depends(require_role("admin"))])
def delete_user(user_id: str, s: Session = Depends(session)):
    """Remove a member and their sessions. Audit events keep the user id (no name or email)."""
    row = s.get(M.User, user_id)
    if row is None or row.organization_id != actor().organization_id:
        raise HTTPException(404, f"User '{user_id}' not found")
    if row.role == "owner":
        owners = s.scalar(select(func.count()).select_from(M.User).filter_by(organization_id=row.organization_id, role="owner"))
        if actor().role != "owner" or owners <= 1:
            raise HTTPException(409, "Only an owner can remove an owner, and an organisation keeps at least one owner")
    for sess in s.scalars(select(M.SessionRow).filter_by(user_id=user_id)).all():
        s.delete(sess)
    s.delete(row)
    audit(s, "user.delete", "user", user_id)
    return Response(status_code=204)


@router.post("/abuse-reports", response_model=S.AbuseReport, status_code=201)
def report_abuse(body: S.AbuseReportCreate, s: Session = Depends(session)):
    rep = S.AbuseReport(id=new_id("abuse"), organization_id=actor().organization_id, reporter_id=actor().user_id,
                        created_at=now(), **body.model_dump())
    save(s, rep)
    audit(s, "abuse.report", body.resource_type, body.resource_id or "-", reason=body.reason)
    return rep


@router.get("/abuse-reports", response_model=list[S.AbuseReport], dependencies=[Depends(require_role("admin"))])
def abuse_reports(s: Session = Depends(session)):
    return list_(s, S.AbuseReport, organization_id=actor().organization_id, order_by="created_at")
