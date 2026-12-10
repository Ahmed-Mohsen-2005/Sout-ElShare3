"""M1-23 privacy workflows: organisation settings, LLM switch, uploads switch, retention purge, deletion of
organisation data and users, abuse reports, audited exports."""
import os
from datetime import timedelta

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest

from services.api.app.api.v1.deps import database, now
from services.api.app.api.v1.privacy import purge_expired
from services.api.app.db import models as M
from services.api.tests.test_auth import V1, auth_on, client, full_study, signup  # noqa: F401  (fixture)


@pytest.fixture()
def owner(auth_on):  # noqa: F811
    return client(signup("Org A", "a@a.com")["token"])


def test_settings_default_and_admin_only(owner):
    assert owner.get(f"{V1}/organization/settings").json() == {"retention_days": None, "allow_llm_agents": True, "allow_uploads": True}
    owner.post(f"{V1}/users", json={"email": "an@a.com", "display_name": "A", "role": "analyst", "password": "analyst pass"})
    an = client(client().post(f"{V1}/auth/session", json={"email": "an@a.com", "password": "analyst pass"}).json()["token"])
    assert an.patch(f"{V1}/organization/settings", json={"retention_days": 30}).status_code == 403
    assert owner.patch(f"{V1}/organization/settings", json={"retention_days": 30}).json()["retention_days"] == 30
    assert owner.patch(f"{V1}/organization/settings", json={"clear_retention": True}).json()["retention_days"] is None


def test_llm_switch_keeps_study_text_away_from_llm_providers(owner, monkeypatch):
    monkeypatch.setattr("services.simulation.simulate.llm_available", lambda: True)
    owner.patch(f"{V1}/organization/settings", json={"allow_llm_agents": False})
    r = owner.post(f"{V1}/brief", json={"text": "Grocery app in Cairo, 30 or 15 EGP per order"})
    assert r.status_code == 200 and r.json()["brief"]["parsed_by"] == "regex"  # no LLM call
    sid = owner.post(f"{V1}/studies", json={"title": "t", "business_problem": "b", "objective": "o"}).json()["id"]
    owner.post(f"{V1}/studies/{sid}/audience", json={"filters": {"governorate": "cairo"}, "target_sample_size": 20})
    owner.post(f"{V1}/studies/{sid}/scenarios", json={"name": "10", "offer": {"product": "App", "category": "food", "price": 10}})
    owner.post(f"{V1}/studies/{sid}/design", json={"research_questions": [], "hypotheses": [], "proposed_sample_size": 20,
                                                    "sample_size_rationale": "x"})
    owner.post(f"{V1}/studies/{sid}/approve")
    assert owner.post(f"{V1}/studies/{sid}/runs", json={"engine": "llm"}).status_code == 403
    run = owner.post(f"{V1}/studies/{sid}/runs", json={"engine": "auto"}).json()
    assert run["engine"] == "rules"


def test_uploads_switch(owner):
    owner.patch(f"{V1}/organization/settings", json={"allow_uploads": False})
    r = owner.post(f"{V1}/uploads", content=b"\x89PNG\r\n\x1a\n" + b"\0" * 32, headers={"content-type": "image/png"})
    assert r.status_code == 403


def test_retention_purge_deletes_only_old_runs_of_the_organisation(owner):
    other = client(signup("Org B", "b@b.com")["token"])
    _, old_run, old_rep = full_study(owner)
    _, new_run, _ = full_study(owner)
    _, b_run, _ = full_study(other)
    with database().session() as s:
        for rid in (old_run, b_run):
            s.get(M.SimulationRun, rid).created_at = now() - timedelta(days=40)
    owner.patch(f"{V1}/organization/settings", json={"retention_days": 30})
    res = owner.post(f"{V1}/privacy/purge").json()
    assert res["runs_deleted"] == 1 and res["retention_days"] == 30
    assert owner.get(f"{V1}/runs/{old_run}").status_code == 404 and owner.get(f"{V1}/reports/{old_rep}").status_code == 404
    assert owner.get(f"{V1}/runs/{new_run}").status_code == 200
    assert other.get(f"{V1}/runs/{b_run}").status_code == 200  # another organisation's data is untouched
    other.patch(f"{V1}/organization/settings", json={"retention_days": 30})
    assert purge_expired(database()) == 1  # the scheduled job applies every organisation's setting
    assert other.get(f"{V1}/runs/{b_run}").status_code == 404


def test_delete_organisation_data_needs_the_name_and_keeps_audit(owner):
    sid, rid, _ = full_study(owner)
    owner.post(f"{V1}/audiences", json={"name": "Cairo", "filters": {"governorate": "cairo"}})
    assert owner.post(f"{V1}/privacy/delete-organization-data", json={"confirm": "org a"}).status_code == 422
    res = owner.post(f"{V1}/privacy/delete-organization-data", json={"confirm": "Org A"}).json()
    assert res["studies_deleted"] == 1 and res["runs_deleted"] == 1 and res["saved_audiences_deleted"] == 1
    assert owner.get(f"{V1}/studies").json() == [] and owner.get(f"{V1}/runs/{rid}").status_code == 404
    actions = {e["action"] for e in owner.get(f"{V1}/audit").json()}
    assert {"privacy.delete_organization_data", "study.create"} <= actions  # the audit trail survives


def test_delete_user_and_last_owner_rule(owner):
    me = owner.get(f"{V1}/me").json()
    owner.post(f"{V1}/users", json={"email": "v@a.com", "display_name": "V", "role": "viewer", "password": "viewer pass"})
    v_token = client().post(f"{V1}/auth/session", json={"email": "v@a.com", "password": "viewer pass"}).json()["token"]
    vid = next(u["id"] for u in owner.get(f"{V1}/users").json() if u["email"] == "v@a.com")
    assert owner.delete(f"{V1}/users/{vid}").status_code == 204
    assert client(v_token).get(f"{V1}/me").status_code == 401  # their sessions are gone
    assert owner.delete(f"{V1}/users/{me['user']['id']}").status_code == 409  # the last owner stays


def test_abuse_reports_and_audited_downloads(owner):
    _, rid, rep = full_study(owner)
    r = owner.post(f"{V1}/abuse-reports", json={"resource_type": "run", "resource_id": rid, "reason": "harmful_content",
                                                 "details": "The quotes include an insult"})
    assert r.status_code == 201 and r.json()["status"] == "open"
    assert [x["id"] for x in owner.get(f"{V1}/abuse-reports").json()] == [r.json()["id"]]
    owner.get(f"{V1}/reports/{rep}/download", params={"format": "xlsx"})
    log = owner.get(f"{V1}/audit").json()
    assert any(e["action"] == "report.download" and e["metadata"]["format"] == "xlsx" for e in log)
    assert any(e["action"] == "abuse.report" for e in log)
