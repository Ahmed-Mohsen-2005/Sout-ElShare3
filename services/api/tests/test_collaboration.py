"""M1-21: comments, shared report links, API keys, plans, usage metering and quotas."""
import json
import os
from datetime import timedelta

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest

from services.api.app.api.v1.deps import database, now
from services.api.app.db import models as M
from services.api.tests.test_auth import V1, auth_on, client, full_study, signup  # noqa: F401  (fixture)


@pytest.fixture()
def orgs(auth_on):  # noqa: F811
    return client(signup("Org A", "a@a.com")["token"]), client(signup("Org B", "b@b.com")["token"])


def test_comments_threads_and_isolation(orgs):
    a, b = orgs
    sid, rid, rep = full_study(a)
    c1 = a.post(f"{V1}/comments", json={"resource_type": "run", "resource_id": rid, "body": "Rural intent looks low"})
    assert c1.status_code == 201
    reply = a.post(f"{V1}/comments", json={"resource_type": "run", "resource_id": rid, "body": "Offline share is 35%",
                                           "parent_id": c1.json()["id"]})
    assert reply.status_code == 201
    assert [x["body"] for x in a.get(f"{V1}/comments", params={"resource_type": "run", "resource_id": rid}).json()] == \
           ["Rural intent looks low", "Offline share is 35%"]
    assert a.post(f"{V1}/comments/{c1.json()['id']}/resolve").json()["resolved"] is True
    # another organisation can neither read nor comment on the run
    assert b.get(f"{V1}/comments", params={"resource_type": "run", "resource_id": rid}).status_code == 404
    assert b.post(f"{V1}/comments", json={"resource_type": "run", "resource_id": rid, "body": "x"}).status_code == 404
    assert b.delete(f"{V1}/comments/{c1.json()['id']}").status_code == 404
    assert a.delete(f"{V1}/comments/{c1.json()['id']}").status_code == 204


def test_shared_report_link_is_read_only_expires_and_can_be_revoked(orgs):
    a, b = orgs
    _, _, rep = full_study(a)
    assert b.post(f"{V1}/reports/{rep}/share").status_code == 404  # not their report
    link = a.post(f"{V1}/reports/{rep}/share", json={"expires_in_days": 7}).json()
    path = link["url"].split("://", 1)[1].split("/", 1)[1]
    anon = client()
    page = anon.get("/" + path)
    assert page.status_code == 200 and "<h2>1. " in page.text and page.headers["x-robots-tag"] == "noindex"
    assert anon.get("/api/v1/shared/reports/not-a-token").status_code == 404
    with database().session() as s:  # expiry
        s.get(M.ShareLink, link["id"]).expires_at = now() - timedelta(seconds=1)
    assert anon.get("/" + path).status_code == 404
    link2 = a.post(f"{V1}/reports/{rep}/share").json()
    assert a.delete(f"{V1}/shares/{link2['id']}").status_code == 204  # revoke
    assert anon.get("/" + link2["url"].split("://", 1)[1].split("/", 1)[1]).status_code == 404


def test_api_keys_authenticate_with_their_role_and_can_be_revoked(orgs):
    a, b = orgs
    created = a.post(f"{V1}/api-keys", json={"name": "Agency tool", "role": "viewer"}).json()
    key = created["key"]
    assert key.startswith("ses_key_") and created["prefix"] == key[:12]
    listed = a.get(f"{V1}/api-keys").json()
    assert listed[0]["id"] == created["id"] and "key" not in listed[0]  # the secret is shown once
    k = client()
    k.headers["X-API-Key"] = key
    assert k.get(f"{V1}/studies").status_code == 200
    assert k.post(f"{V1}/studies", json={"title": "t", "business_problem": "b", "objective": "o"}).status_code == 403  # viewer key
    bearer = client(key)  # also accepted as a Bearer token
    assert bearer.get(f"{V1}/studies").status_code == 200  # also accepted as a Bearer token
    assert bearer.get(f"{V1}/me").status_code == 404  # an API key is not a user account
    sid, _, _ = full_study(a)
    assert k.get(f"{V1}/studies/{sid}").status_code == 200 and b.get(f"{V1}/studies/{sid}").status_code == 404
    assert a.delete(f"{V1}/api-keys/{created['id']}").status_code == 204
    assert k.get(f"{V1}/studies").status_code == 401
    assert b.delete(f"{V1}/api-keys/{created['id']}").status_code == 404


def test_usage_is_metered_from_stored_runs(orgs):
    a, b = orgs
    full_study(a)
    u = a.get(f"{V1}/usage").json()
    assert u["runs"] == 1 and u["agents_simulated"] == 20 and u["reports"] == 1 and u["plan"] == "pilot"
    assert u["llm_calls"] == 0 and u["llm_cost_usd"] is None or u["llm_cost_usd"] == 0
    assert b.get(f"{V1}/usage").json()["runs"] == 0
    assert a.get(f"{V1}/usage", params={"month": "2020-01"}).json()["runs"] == 0
    assert a.get(f"{V1}/usage", params={"month": "jan"}).status_code == 422


def test_plans_have_no_invented_prices_and_quotas_are_enforced(orgs, monkeypatch):
    a, _ = orgs
    plans = a.get(f"{V1}/plans").json()
    assert {p["name"] for p in plans} >= {"pilot", "starter", "pro", "agency", "enterprise"}
    assert all(p["price"] is None and p["limits"] == {"runs_per_month": None, "max_agents": None} for p in plans)
    monkeypatch.setenv("SES_PLANS_JSON", json.dumps({"starter": {"runs_per_month": 1, "max_agents": 25}}))
    assert a.put(f"{V1}/organization/plan", json={"plan": "starter"}).json()["limits"]["runs_per_month"] == 1
    sid, _, _ = full_study(a)  # first run allowed
    r = a.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"})
    assert r.status_code == 403 and "1 runs per month" in r.text
    assert a.put(f"{V1}/organization/plan", json={"plan": "platinum"}).status_code == 422
    assert any(e["action"] == "plan.change" for e in a.get(f"{V1}/audit").json())
