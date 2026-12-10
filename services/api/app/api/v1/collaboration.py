"""Comments, shared report links, API keys, plans and usage metering (task M1-21, blueprint 7.12, 18)."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from services.api.app import plans as P
from services.api.app import schemas as S
from services.api.app.auth import new_token, token_hash
from services.api.app.db import get, list_, save
from services.api.app.db import models as M

from .deps import API_KEY_PREFIX, actor, audit, must_get, new_id, now, require_role, session

router = APIRouter(tags=["collaboration"])
public = APIRouter(tags=["collaboration"])
TARGET = {"study": S.Study, "run": S.SimulationRun, "report": S.Report}


# ------------------------------------------------------------------ comments
@router.get("/comments", response_model=list[S.Comment])
def comments(resource_type: S.CommentTarget, resource_id: str, s: Session = Depends(session)):
    must_get(s, TARGET[resource_type], resource_id)  # 404 for another organisation's resource
    return list_(s, S.Comment, resource_type=resource_type, resource_id=resource_id, order_by="created_at")


@router.post("/comments", response_model=S.Comment, status_code=201)
def add_comment(body: S.CommentCreate, s: Session = Depends(session)):
    must_get(s, TARGET[body.resource_type], body.resource_id)
    if body.parent_id:
        parent = get(s, S.Comment, body.parent_id)
        if parent is None or parent.resource_id != body.resource_id or parent.organization_id != actor().organization_id:
            raise HTTPException(422, "Reply to a comment on the same resource")
    c = S.Comment(id=new_id("cm"), organization_id=actor().organization_id, user_id=actor().user_id,
                  created_at=now(), **body.model_dump())
    save(s, c)
    audit(s, "comment.create", body.resource_type, body.resource_id, comment_id=c.id)
    return c


def _own_comment(s, comment_id):
    c = get(s, S.Comment, comment_id)
    if c is None or c.organization_id != actor().organization_id:
        raise HTTPException(404, f"Comment '{comment_id}' not found")
    return c


@router.post("/comments/{comment_id}/resolve", response_model=S.Comment)
def resolve_comment(comment_id: str, s: Session = Depends(session)):
    c = _own_comment(s, comment_id).model_copy(update={"resolved": True})
    save(s, c)
    return c


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(comment_id: str, s: Session = Depends(session)):
    """Authors delete their own comments; admins any comment of the organisation."""
    from services.api.app.auth import at_least
    c = _own_comment(s, comment_id)
    if c.user_id != actor().user_id and not at_least(actor().role, "admin"):
        raise HTTPException(403, "Only the author or an admin can delete a comment")
    s.delete(s.get(M.Comment, comment_id))
    audit(s, "comment.delete", c.resource_type, c.resource_id, comment_id=comment_id)
    return Response(status_code=204)


# ------------------------------------------------------------------ shared report links
@router.post("/reports/{report_id}/share", response_model=S.ShareLinkInfo, status_code=201)
def share_report(report_id: str, request: Request, body: S.ShareCreate = S.ShareCreate(), s: Session = Depends(session)):
    must_get(s, S.Report, report_id)
    token, expires = new_token(), now() + timedelta(days=body.expires_in_days)
    link = M.ShareLink(id=new_id("share"), token_hash=token_hash(token), report_id=report_id,
                       organization_id=actor().organization_id, created_by=actor().user_id, created_at=now(),
                       expires_at=expires, revoked=False)
    s.add(link)
    audit(s, "report.share", "report", report_id, share_id=link.id, expires_at=expires.isoformat())
    return S.ShareLinkInfo(id=link.id, report_id=report_id, expires_at=expires,
                           url=str(request.base_url).rstrip("/") + f"/api/v1/shared/reports/{token}")


@router.delete("/shares/{share_id}", status_code=204)
def revoke_share(share_id: str, s: Session = Depends(session)):
    row = s.get(M.ShareLink, share_id)
    if row is None or row.organization_id != actor().organization_id:
        raise HTTPException(404, f"Share link '{share_id}' not found")
    row.revoked = True
    audit(s, "report.share_revoke", "report", row.report_id, share_id=share_id)
    return Response(status_code=204)


@public.get("/shared/reports/{token}", response_class=HTMLResponse)
def shared_report(token: str, s: Session = Depends(session)):
    """Read-only report for people without an account. Expired or revoked links answer 404."""
    from .trust_reports import _report_html
    row = s.scalars(select(M.ShareLink).filter_by(token_hash=token_hash(token))).first()
    if row is None:
        raise HTTPException(404, "This link does not exist, has expired or was revoked")
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if row.revoked or expires <= now():
        raise HTTPException(404, "This link does not exist, has expired or was revoked")
    report = s.get(M.Report, row.report_id)
    return HTMLResponse(_report_html(s, report.run_id), headers={"X-Robots-Tag": "noindex", "Cache-Control": "no-store"})


# ------------------------------------------------------------------ API keys
@router.get("/api-keys", response_model=list[S.ApiKeyInfo], dependencies=[Depends(require_role("admin"))])
def api_keys(s: Session = Depends(session)):
    rows = s.scalars(select(M.ApiKey).filter_by(organization_id=actor().organization_id).order_by(M.ApiKey.created_at)).all()
    return [S.ApiKeyInfo(id=r.id, name=r.name, prefix=r.prefix, role=r.role, created_at=r.created_at,
                         last_used_at=r.last_used_at, revoked_at=r.revoked_at) for r in rows]


@router.post("/api-keys", response_model=S.ApiKeyCreated, status_code=201, dependencies=[Depends(require_role("admin"))])
def create_api_key(body: S.ApiKeyCreate, s: Session = Depends(session)):
    key = API_KEY_PREFIX + new_token()
    row = M.ApiKey(id=new_id("key"), organization_id=actor().organization_id, name=body.name, prefix=key[:12],
                   key_hash=token_hash(key), role=body.role, created_by=actor().user_id, created_at=now())
    s.add(row)
    audit(s, "api_key.create", "api_key", row.id, role=body.role)
    return S.ApiKeyCreated(id=row.id, name=row.name, prefix=row.prefix, role=row.role, created_at=row.created_at, key=key)


@router.delete("/api-keys/{key_id}", status_code=204, dependencies=[Depends(require_role("admin"))])
def revoke_api_key(key_id: str, s: Session = Depends(session)):
    row = s.get(M.ApiKey, key_id)
    if row is None or row.organization_id != actor().organization_id:
        raise HTTPException(404, f"API key '{key_id}' not found")
    row.revoked_at = now()
    audit(s, "api_key.revoke", "api_key", key_id)
    return Response(status_code=204)


# ------------------------------------------------------------------ plans and usage
def org_plan(s) -> str:
    row = s.get(M.Organization, actor().organization_id)
    return row.plan if row else "hackathon"


def _period(month: str | None):
    start = datetime.strptime(month, "%Y-%m").replace(tzinfo=timezone.utc) if month else now().replace(
        day=1, hour=0, minute=0, second=0, microsecond=0)
    end = (start + timedelta(days=32)).replace(day=1)
    return start, end


def usage_for(s, month: str | None = None) -> S.Usage:
    from .privacy import _org_study_ids
    start, end = _period(month)
    ids = _org_study_ids(s, actor().organization_id)
    runs = s.scalars(select(M.SimulationRun).where(M.SimulationRun.study_id.in_(ids))
                     .where(M.SimulationRun.created_at >= start).where(M.SimulationRun.created_at < end)).all()
    costs = [(r.cost or {}).get("cost_usd") for r in runs if (r.cost or {}).get("llm_calls")]
    reports = s.scalar(select(func.count()).select_from(M.Report).where(M.Report.run_id.in_([r.id for r in runs]))) if runs else 0
    plan = org_plan(s)
    lim = S.PlanLimits(**P.limits(plan))
    return S.Usage(
        organization_id=actor().organization_id, plan=plan, period=start.strftime("%Y-%m"), runs=len(runs),
        agents_simulated=sum(r.sample_size * max(len(r.scenario_ids), 1) for r in runs),
        llm_calls=sum((r.cost or {}).get("llm_calls", 0) for r in runs),
        input_tokens=sum((r.cost or {}).get("input_tokens", 0) for r in runs),
        output_tokens=sum((r.cost or {}).get("output_tokens", 0) for r in runs),
        llm_cost_usd=None if any(c is None for c in costs) else round(sum(costs), 4),
        reports=reports, limits=lim,
        runs_remaining=None if lim.runs_per_month is None else max(0, lim.runs_per_month - len(runs)))


def check_quota(s, sample_size: int):
    """Refuse a run the organisation's plan does not allow (no limits unless configured)."""
    u = usage_for(s)
    if u.limits.runs_per_month is not None and u.runs >= u.limits.runs_per_month:
        raise HTTPException(403, f"The {u.plan} plan allows {u.limits.runs_per_month} runs per month; this month has {u.runs}")
    if u.limits.max_agents is not None and sample_size > u.limits.max_agents:
        raise HTTPException(403, f"The {u.plan} plan allows up to {u.limits.max_agents} agents per run")


@router.get("/usage", response_model=S.Usage)
def usage(month: str | None = None, s: Session = Depends(session)):
    """Usage of your organisation in a month (YYYY-MM, default this month), metered from stored runs."""
    try:
        return usage_for(s, month)
    except ValueError:
        raise HTTPException(422, "month must be YYYY-MM")


@router.get("/plans", response_model=list[S.Plan])
def list_plans():
    return [S.Plan(name=n, limits=S.PlanLimits(**lim)) for n, lim in P.plans().items()]


@router.put("/organization/plan", response_model=S.Usage, dependencies=[Depends(require_role("owner"))])
def change_plan(body: S.PlanChange, s: Session = Depends(session)):
    """Change the organisation's plan. Payment is not handled here: until prices are validated in pilots, a plan
    change is an owner decision recorded in the audit log."""
    if body.plan not in P.plans():
        raise HTTPException(422, f"Unknown plan '{body.plan}'; see GET /api/v1/plans")
    row = s.get(M.Organization, actor().organization_id)
    old, row.plan = row.plan, body.plan
    audit(s, "plan.change", "organization", row.id, old=old, new=body.plan)
    s.flush()
    return usage_for(s)
