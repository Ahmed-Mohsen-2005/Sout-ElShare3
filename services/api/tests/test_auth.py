"""M1-20 accounts and isolation: with SES_AUTH=on each organisation sees only its own studies, runs and reports;
viewers are read-only; sessions expire on logout; actions are audited. With SES_AUTH=off nothing changes."""
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app.api.v1.deps import set_database
from services.api.app.auth import hash_password, verify_password
from services.api.app.db import Database
from services.api.app.main import app

V1 = "/api/v1"
OFFER = {"product": "Grocery app", "category": "food", "price": 10, "purchases_per_month": 4}


@pytest.fixture()
def auth_on(tmp_path, monkeypatch):
    monkeypatch.setenv("SES_AUTH", "on")
    set_database(Database(f"sqlite:///{tmp_path / 'a.sqlite'}").migrate())
    yield
    set_database(None)


def client(token=None):
    c = TestClient(app)
    if token:
        c.headers["Authorization"] = f"Bearer {token}"
    return c


def signup(org, email):
    r = TestClient(app).post(f"{V1}/organizations", json={"organization_name": org, "email": email,
                                                          "password": "correct horse", "display_name": org})
    assert r.status_code == 201, r.text
    return r.json()


def full_study(c):
    sid = c.post(f"{V1}/studies", json={"title": "t", "business_problem": "fee?", "objective": "o"}).json()["id"]
    c.post(f"{V1}/studies/{sid}/audience", json={"filters": {"governorate": "cairo"}, "target_sample_size": 20})
    c.post(f"{V1}/studies/{sid}/scenarios", json={"name": "10", "offer": OFFER})
    c.post(f"{V1}/studies/{sid}/design", json={"research_questions": [], "hypotheses": [], "proposed_sample_size": 20,
                                                "sample_size_rationale": "x"})
    c.post(f"{V1}/studies/{sid}/approve")
    rid = c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}).json()["id"]
    rep = c.post(f"{V1}/runs/{rid}/reports").json()["id"]
    return sid, rid, rep


def test_password_hashing():
    h = hash_password("correct horse")
    assert h.startswith("scrypt$") and "correct horse" not in h
    assert verify_password("correct horse", h) and not verify_password("wrong", h) and not verify_password("x", None)


def test_no_session_no_data(auth_on):
    assert client().get(f"{V1}/studies").status_code == 401
    assert client("not-a-token").get(f"{V1}/me").status_code == 401
    assert client().get("/api/meta").status_code == 200  # public metadata stays open
    assert client().get("/api/runs").status_code == 403  # legacy store has no organisations


def test_organisations_are_isolated(auth_on):
    a, b = signup("Org A", "a@a.com"), signup("Org B", "b@b.com")
    ca, cb = client(a["token"]), client(b["token"])
    sid, rid, rep = full_study(ca)
    assert ca.get(f"{V1}/runs/{rid}").json()["status"] == "completed"
    assert [s["id"] for s in ca.get(f"{V1}/studies").json()] == [sid]
    assert cb.get(f"{V1}/studies").json() == []
    for path in (f"/studies/{sid}", f"/studies/{sid}/scenarios", f"/studies/{sid}/personas", f"/runs/{rid}",
                 f"/runs/{rid}/summary", f"/runs/{rid}/events", f"/runs/{rid}/council", f"/runs/{rid}/next-test",
                 f"/runs/{rid}/evidence", f"/reports/{rep}", f"/reports/{rep}/download", f"/pipeline/{sid}"):
        assert cb.get(V1 + path).status_code == 404, path
    assert cb.patch(f"{V1}/studies/{sid}", json={"title": "x"}).status_code == 404
    assert cb.delete(f"{V1}/studies/{sid}").status_code == 404
    assert cb.post(f"{V1}/runs/{rid}/playback").status_code == 404
    assert cb.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}).status_code == 404
    assert ca.get(f"{V1}/studies/{sid}").status_code == 200  # still there for its owner


def test_roles_and_audit(auth_on):
    owner = signup("Org A", "owner@a.com")
    co = client(owner["token"])
    assert owner["me"]["role"] == "owner" and len(owner["me"]["workspaces"]) == 1
    assert co.post(f"{V1}/users", json={"email": "v@a.com", "display_name": "V", "role": "viewer",
                                        "password": "viewer pass"}).status_code == 201
    assert co.post(f"{V1}/users", json={"email": "an@a.com", "display_name": "A", "role": "analyst",
                                        "password": "analyst pass"}).status_code == 201
    viewer = client().post(f"{V1}/auth/session", json={"email": "V@a.com", "password": "viewer pass"}).json()
    analyst = client().post(f"{V1}/auth/session", json={"email": "an@a.com", "password": "analyst pass"}).json()
    cv, can = client(viewer["token"]), client(analyst["token"])
    sid = can.post(f"{V1}/studies", json={"title": "t", "business_problem": "b", "objective": "o"}).json()["id"]
    assert cv.get(f"{V1}/studies/{sid}").status_code == 200  # same organisation: viewers read
    assert cv.patch(f"{V1}/studies/{sid}", json={"title": "x"}).status_code == 403  # but never write
    assert can.post(f"{V1}/workspaces", json={"name": "W2"}).status_code == 403  # admin only
    assert can.get(f"{V1}/audit").status_code == 403
    assert co.post(f"{V1}/workspaces", json={"name": "W2"}).status_code == 201
    log = co.get(f"{V1}/audit").json()
    actions = {e["action"] for e in log}
    assert {"auth.login", "user.create", "study.create", "workspace.create"} <= actions
    assert all(e["organization_id"] == owner["me"]["organization"]["id"] for e in log)
    assert client().post(f"{V1}/auth/session", json={"email": "v@a.com", "password": "nope"}).status_code == 401
    assert client().post(f"{V1}/organizations", json={"organization_name": "Org X", "email": "owner@a.com",
                                                      "password": "12345678", "display_name": "x"}).status_code == 409


def test_logout_ends_the_session(auth_on):
    c = client(signup("Org A", "a@a.com")["token"])
    assert c.get(f"{V1}/me").status_code == 200
    assert c.delete(f"{V1}/auth/session").status_code == 204
    assert c.get(f"{V1}/me").status_code == 401


def test_saved_audiences_are_per_organisation(auth_on):
    ca, cb = client(signup("Org A", "a@a.com")["token"]), client(signup("Org B", "b@b.com")["token"])
    aud = ca.post(f"{V1}/audiences", json={"name": "Cairo urban", "filters": {"governorate": "cairo", "area": "urban"}})
    assert aud.status_code == 201
    assert len(ca.get(f"{V1}/audiences").json()) == 1 and cb.get(f"{V1}/audiences").json() == []
    assert cb.delete(f"{V1}/audiences/{aud.json()['id']}").status_code == 404
    assert ca.post(f"{V1}/audiences", json={"name": "x", "filters": {"age_min": 30}}).status_code == 422


def test_auth_off_keeps_the_demo_working(tmp_path, monkeypatch):
    monkeypatch.delenv("SES_AUTH", raising=False)
    set_database(Database(f"sqlite:///{tmp_path / 'off.sqlite'}").migrate())
    try:
        c = client()
        me = c.get(f"{V1}/me").json()
        assert me["auth"] == "off" and me["organization"]["id"] == "org-demo" and me["role"] == "owner"
        st = c.post(f"{V1}/studies", json={"title": "t", "business_problem": "b", "objective": "o"}).json()
        assert st["organization_id"] == "org-demo" and st["workspace_id"] == "ws-demo"
        assert c.get("/api/runs").status_code == 200  # legacy endpoints stay open
    finally:
        set_database(None)
