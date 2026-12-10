"""Accounts, organisations, workspaces, users, audit log and saved audiences (task M1-20, blueprint 15.1)."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from services.api.app import schemas as S
from services.api.app.auth import (DEMO_ACTOR, Actor, auth_enabled, hash_password, new_token, session_hours,
                                   set_actor, token_hash, verify_password)
from services.api.app.db import get, list_, save
from services.api.app.db import models as M

from .deps import actor, audit, check_filters, must_get, new_id, now, request_token, require_role, session

public = APIRouter(tags=["accounts"])   # no session needed
router = APIRouter(tags=["accounts"])   # behind bind_actor


def _me(s, a: Actor) -> S.Me:
    return S.Me(user=must_get(s, S.User, a.user_id), organization=must_get(s, S.Organization, a.organization_id),
                role=a.role, auth="on" if auth_enabled() else "off",
                workspaces=list_(s, S.Workspace, organization_id=a.organization_id, order_by="id"))


def _login(s, user_row, response: Response) -> S.LoginResult:
    token, expires = new_token(), now() + timedelta(hours=session_hours())
    s.add(M.SessionRow(token_hash=token_hash(token), user_id=user_row.id, created_at=now(), expires_at=expires))
    a = Actor(user_row.id, user_row.organization_id, user_row.role)
    set_actor(a)
    audit(s, "auth.login", "user", user_row.id)
    response.set_cookie("ses_session", token, httponly=True, samesite="lax", max_age=int(session_hours() * 3600))
    return S.LoginResult(token=token, expires_at=expires, me=_me(s, a))


@public.post("/organizations", response_model=S.LoginResult, status_code=201)
def signup(body: S.Signup, response: Response, s: Session = Depends(session)):
    """Create an organisation with its owner and a first workspace, and log the owner in."""
    if s.scalar(select(func.count()).select_from(M.User).where(func.lower(M.User.email) == body.email.lower())):
        raise HTTPException(409, "An account with this email already exists")
    t = now()
    org = S.Organization(id=new_id("org"), name=body.organization_name, plan="pilot", created_at=t)
    save(s, org)
    user = S.User(id=new_id("user"), organization_id=org.id, email=body.email.lower(), display_name=body.display_name,
                  role="owner", created_at=t)
    save(s, user, password_hash=hash_password(body.password))
    save(s, S.Workspace(id=new_id("ws"), organization_id=org.id, name="Main workspace", created_at=t))
    s.flush()
    return _login(s, s.get(M.User, user.id), response)


@public.post("/auth/session", response_model=S.LoginResult, status_code=201)
def login(body: S.LoginRequest, response: Response, s: Session = Depends(session)):
    row = s.scalars(select(M.User).where(func.lower(M.User.email) == body.email.lower())).first()
    if row is None or not verify_password(body.password, row.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return _login(s, row, response)


@router.delete("/auth/session", status_code=204)
def logout(request: Request, response: Response, s: Session = Depends(session)):
    token = request_token(request)
    if token and (row := s.get(M.SessionRow, token_hash(token))):
        s.delete(row)
        audit(s, "auth.logout", "user", actor().user_id)
    response.delete_cookie("ses_session")
    return Response(status_code=204)


@router.get("/me", response_model=S.Me)
def me(s: Session = Depends(session)):
    return _me(s, actor())


@router.get("/organizations", response_model=list[S.Organization])
def organizations(s: Session = Depends(session)):
    """Your organisation (one per account in this version)."""
    return [must_get(s, S.Organization, actor().organization_id)]


# ------------------------------------------------------------------ workspaces and users
@router.get("/workspaces", response_model=list[S.Workspace])
def workspaces(s: Session = Depends(session)):
    return list_(s, S.Workspace, organization_id=actor().organization_id, order_by="id")


@router.post("/workspaces", response_model=S.Workspace, status_code=201, dependencies=[Depends(require_role("admin"))])
def create_workspace(body: S.WorkspaceCreate, s: Session = Depends(session)):
    ws = S.Workspace(id=new_id("ws"), organization_id=actor().organization_id, name=body.name, created_at=now())
    save(s, ws)
    audit(s, "workspace.create", "workspace", ws.id, name=body.name)
    return ws


@router.get("/users", response_model=list[S.User], dependencies=[Depends(require_role("admin"))])
def users(s: Session = Depends(session)):
    return list_(s, S.User, organization_id=actor().organization_id, order_by="id")


@router.post("/users", response_model=S.User, status_code=201, dependencies=[Depends(require_role("admin"))])
def create_user(body: S.UserCreate, s: Session = Depends(session)):
    """Add a member to your organisation. Only an owner can add another owner."""
    if body.role == "owner" and actor().role != "owner":
        raise HTTPException(403, "Only an owner can add an owner")
    if s.scalar(select(func.count()).select_from(M.User).where(func.lower(M.User.email) == body.email.lower())):
        raise HTTPException(409, "An account with this email already exists")
    user = S.User(id=new_id("user"), organization_id=actor().organization_id, email=body.email.lower(),
                  display_name=body.display_name, role=body.role, created_at=now())
    save(s, user, password_hash=hash_password(body.password))
    audit(s, "user.create", "user", user.id, role=body.role)
    return user


@router.get("/audit", response_model=list[S.AuditEvent], dependencies=[Depends(require_role("admin"))])
def audit_log(limit: int = 200, s: Session = Depends(session)):
    rows = s.scalars(select(M.AuditEvent).filter_by(organization_id=actor().organization_id)
                     .order_by(M.AuditEvent.timestamp.desc()).limit(min(max(limit, 1), 1000))).all()
    return [get(s, S.AuditEvent, r.id) for r in rows]


# ------------------------------------------------------------------ saved audiences
@router.get("/audiences", response_model=list[S.SavedAudience])
def saved_audiences(s: Session = Depends(session)):
    return list_(s, S.SavedAudience, organization_id=actor().organization_id, order_by="id")


@router.post("/audiences", response_model=S.SavedAudience, status_code=201)
def save_audience(body: S.SavedAudienceCreate, s: Session = Depends(session)):
    """A reusable audience for the organisation (filters are checked like study audiences)."""
    check_filters(body.filters)
    aud = S.SavedAudience(id=new_id("sa"), organization_id=actor().organization_id, created_by=actor().user_id,
                          created_at=now(), **body.model_dump())
    save(s, aud)
    audit(s, "audience.save", "saved_audience", aud.id, name=body.name)
    return aud


@router.delete("/audiences/{audience_id}", status_code=204)
def delete_audience(audience_id: str, s: Session = Depends(session)):
    row = s.get(M.SavedAudience, audience_id)
    if row is None or row.organization_id != actor().organization_id:
        raise HTTPException(404, f"Saved audience '{audience_id}' not found")
    s.delete(row)
    audit(s, "audience.delete", "saved_audience", audience_id)
    return Response(status_code=204)


__all__ = ["public", "router", "DEMO_ACTOR"]
