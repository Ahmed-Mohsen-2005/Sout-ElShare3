"""Issue #80 / F11: SES_PUBLIC_DEMO=1 closes destructive and admin routes while auth is off, caps run sizes, turns
LLM agents off and limits run creation per visitor per hour. With the flag unset nothing changes."""
import asyncio
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app import schemas as S
from services.api.app.api.v1.deps import database, set_database
from services.api.app.db import Database
from services.api.app.main import app
from services.api.app.ops import config_problems
from services.api.app.security import RateLimiter, client_ip, denied_on_public_demo, is_create
from services.api.tests.test_api_v1 import V1, ready_study

c = TestClient(app)
DENIED = [
    ("DELETE", "/api/v1/studies/st-1"), ("DELETE", "/api/v1/comments/c-1"), ("DELETE", "/api/v1/shares/sh-1"),
    ("DELETE", "/api/v1/users/u-1"), ("DELETE", "/api/v1/api-keys/k-1"), ("DELETE", "/api/v1/audiences/a-1"),
    ("DELETE", "/api/v1/population/audiences/a-1"),
    ("POST", "/api/v1/privacy/purge"), ("POST", "/api/v1/privacy/purge/"), ("POST", "/API/V1/privacy/purge"),
    ("POST", "/api/v1/privacy/delete-organization-data"), ("PATCH", "/api/v1/organization/settings"),
    ("PUT", "/api/v1/organization/plan"), ("POST", "/api/v1/organizations"), ("POST", "/api/v1/workspaces"),
    ("GET", "/api/v1/users"), ("POST", "/api/v1/users"), ("GET", "/api/v1/api-keys"), ("POST", "/api/v1/api-keys"),
    ("GET", "/api/v1/audit"), ("GET", "/api/v1/abuse-reports"), ("POST", "/api/v1/trust/evaluations"),
    ("POST", "/api/v1/trust/evaluations/run"), ("POST", "/api/v1/trust/sensitivity/run"),
    ("POST", "/api/v1/trust/human-validation/studies"),
]


@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    for k in ("SES_PUBLIC_DEMO", "SES_AUTH", "SES_PUBLIC_DEMO_ALLOW_LLM", "SES_TRUST_PROXY"):
        monkeypatch.delenv(k, raising=False)
    set_database(Database(f"sqlite:///{tmp_path / 'pd.sqlite'}").migrate())
    limiters = (app.state.create_limiter, app.state.demo_rate_limiter)
    app.state.demo_rate_limiter = RateLimiter(0)
    yield
    app.state.create_limiter, app.state.demo_rate_limiter = limiters
    set_database(None)


@pytest.fixture()
def demo(monkeypatch):
    monkeypatch.setenv("SES_PUBLIC_DEMO", "1")


@pytest.mark.parametrize("method,path", DENIED)
def test_denylisted_routes_are_read_only(demo, method, path):
    r = c.request(method, path, json={})
    assert r.status_code == 403, (method, path, r.text)
    assert r.json()["code"] == "public_demo_read_only" and r.headers["x-content-type-options"] == "nosniff"


def test_method_override_header_is_not_a_way_around():
    os.environ["SES_PUBLIC_DEMO"] = "1"
    try:
        r = c.post("/api/v1/privacy/purge", headers={"X-HTTP-Method-Override": "GET"})
        assert r.status_code == 403
    finally:
        del os.environ["SES_PUBLIC_DEMO"]


def test_reads_shared_links_and_cancel_stay_open(demo):
    assert c.get("/api/meta").status_code == 200 and c.get(f"{V1}/studies").status_code == 200
    assert not denied_on_public_demo("POST", "/api/v1/runs/run-1/cancel")
    assert not denied_on_public_demo("GET", "/api/v1/shared/reports/tok")
    assert not denied_on_public_demo("POST", "/api/v1/studies")


def test_flag_off_changes_nothing():
    created = c.post(f"{V1}/api-keys", json={"name": "local tool", "role": "viewer"})
    assert created.status_code == 201
    assert c.post(f"{V1}/privacy/purge").status_code != 403
    assert c.get("/api/meta").json()["public_demo"] is False


def test_auth_on_lifts_the_denylist_for_admins(demo, monkeypatch):
    monkeypatch.setenv("SES_AUTH", "on")
    from services.api.tests.test_auth import signup
    tok = signup("Org A", "admin@a.com")["token"]  # signup itself is allowed once auth decides
    r = TestClient(app, headers={"Authorization": f"Bearer {tok}"}).post(f"{V1}/api-keys", json={"name": "x", "role": "viewer"})
    assert r.status_code == 201


def test_sample_size_and_rounds_caps(demo):
    sid = c.post(f"{V1}/studies", json={"title": "t", "business_problem": "b", "objective": "o"}).json()["id"]
    r = c.post(f"{V1}/studies/{sid}/audience", json={"filters": {"governorate": "cairo"}, "target_sample_size": 500})
    assert r.status_code == 422 and "sample size <= 200 (got 500)" in r.json()["detail"]
    sid = ready_study(n=20)
    r = c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules", "rounds": 5})
    assert r.status_code == 422 and "rounds <= 3 (got 5)" in r.json()["detail"]
    r = c.post(f"{V1}/population/preview", json={"sample_size": 300})
    assert r.status_code == 422 and "200" in r.json()["detail"]
    r = c.post("/api/study", json={"engine": "rules", "n": 400})
    assert r.status_code == 422 and "200" in r.json()["detail"]


def test_llm_gate(demo, monkeypatch):
    sid = ready_study(n=20)
    r = c.post(f"{V1}/studies/{sid}/runs", json={"engine": "llm"})
    assert r.status_code == 403 and "public demo" in r.json()["detail"]
    r = c.post(f"{V1}/studies/{sid}/runs", json={"engine": "auto"})
    assert r.status_code == 202 and r.json()["engine"] == "rules"
    assert c.post("/api/study", json={"engine": "llm", "n": 20}).status_code == 403
    monkeypatch.setenv("SES_PUBLIC_DEMO_ALLOW_LLM", "1")
    r = c.post(f"{V1}/studies/{sid}/runs", json={"engine": "llm"})
    assert r.status_code != 403 or "public demo" not in r.json()["detail"]  # gate lifted (400 without credentials)


def test_hourly_creation_quota(demo):
    clock = {"t": 0.0}
    app.state.create_limiter = RateLimiter(20, window_s=3600, clock=lambda: clock["t"])
    codes = [c.post(f"{V1}/pipeline", json={"text": "Grocery app in Cairo, 10 or 5 EGP"}).status_code for _ in range(21)]
    assert codes[:20] == [201] * 20 and codes[20] == 429
    r = c.post(f"{V1}/pipeline", json={"text": "x"})
    assert r.json()["code"] == "public_demo_quota" and int(r.headers["retry-after"]) > 3000
    clock["t"] = 3601
    assert c.post(f"{V1}/pipeline", json={"text": "Grocery app in Cairo, 10 or 5 EGP"}).status_code == 201


def test_create_matching_and_client_ip(monkeypatch):
    assert is_create("POST", "/api/v1/studies/st-1/runs") and is_create("POST", "/api/v1/pipeline/st-1/resume")
    assert is_create("POST", "/api/study") and is_create("POST", "/api/v1/creative/compare")
    assert not is_create("GET", "/api/v1/studies/st-1/runs") and not is_create("POST", "/api/v1/studies")

    class Req:
        headers = {"x-forwarded-for": "203.0.113.9, 10.0.0.1"}
        client = type("C", (), {"host": "10.0.0.1"})()
    assert client_ip(Req()) == "10.0.0.1"  # spoofable header ignored without SES_TRUST_PROXY
    monkeypatch.setenv("SES_TRUST_PROXY", "1")
    assert client_ip(Req()) == "203.0.113.9"


def test_limiter_hour_window():
    lim = RateLimiter(2, window_s=3600)
    assert lim.check("k", now=0) == 0 and lim.check("k", now=10) == 0 and lim.check("k", now=20) > 3500
    assert lim.check("k", now=3601) == 0


def test_meta_reports_limits(demo):
    m = c.get("/api/meta").json()
    assert m["public_demo"] is True
    assert m["public_demo_limits"] == {"max_n": 200, "max_rounds": 3, "max_repeats": 3, "max_creatives": 4,
                                       "llm_allowed": False, "runs_per_hour": 20}


def test_config_accepts_auth_off_only_on_a_public_demo(monkeypatch):
    monkeypatch.setenv("SES_ENV", "staging")
    monkeypatch.setenv("SES_CORS_ORIGINS", "https://demo.example")
    monkeypatch.setenv("SES_DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("SES_RATE_LIMIT_PER_MIN", "30")
    assert any("SES_AUTH" in p for p in config_problems())
    monkeypatch.setenv("SES_PUBLIC_DEMO", "1")
    assert config_problems() == []


def test_in_process_seed_flow_is_not_capped(demo):
    """#101 seeds the hosted demo in-process: set_audience(n=100) and pipeline.resume(rules) must pass."""
    from services.api.app.api.v1 import studies
    from services.orchestrator import pipeline
    db = database()
    st = asyncio.run(pipeline.start(db, "Grocery delivery app in Mansoura: 10 EGP or 5 EGP per order?", None,
                                    use_llm=False, max_n=1000))
    with db.session() as s:
        studies.set_audience(st.study_id, S.AudienceCreate(filters=S.AudienceFilters(governorate="dakahlia"),
                                                           target_sample_size=100), s=s)
        s.commit()
    c.post(f"{V1}/studies/{st.study_id}/approve", json={"approved_by": "seed"})
    done = asyncio.run(pipeline.resume(db, st.study_id, S.PipelineResume(engine="rules", seed=7)))
    assert done.status == "completed"
