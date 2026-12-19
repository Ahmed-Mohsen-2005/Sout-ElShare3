"""Issue #77 / F04: the Trust Agent reviews every pipeline report, the benchmark check uses M2's measured benchmark,
and report wording comes from the trust status stored with the run. A failing report is shown as not final."""
import os
import sys
import types

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app import schemas as S
from services.api.app.api.v1 import runner
from services.api.app.api.v1.deps import database, set_database
from services.api.app.db import Database
from services.api.app.db import models as M
from services.api.app.main import app
from services.orchestrator import trust
from services.orchestrator.pipeline import CLAIMS_CHECK, trust_checks

c = TestClient(app)
V1 = "/api/v1"
IDEA = "Grocery delivery app in Mansoura for families: delivery fee 10 EGP or 5 EGP per order?"


@pytest.fixture(autouse=True, params=["graph", "plain"])
def db(tmp_path, request, monkeypatch):
    monkeypatch.setenv("SES_ORCHESTRATOR", request.param)
    set_database(Database(f"sqlite:///{tmp_path / 't.sqlite'}").migrate())
    yield
    set_database(None)
    runner.set_executor(None)


def _pipeline():
    sid = c.post(f"{V1}/pipeline", json={"text": IDEA}).json()["study_id"]
    c.post(f"{V1}/studies/{sid}/approve", json={"approved_by": "u1"})
    c.post(f"{V1}/pipeline/{sid}/resume", json={"engine": "rules"})
    return c.get(f"{V1}/pipeline/{sid}").json()


def _node(state, name):
    return next(n for n in state["nodes"] if n["node"] == name)


def test_default_pipeline_passes_the_review_and_cites_the_measured_benchmark():
    st = _pipeline()
    assert st["status"] == "completed" and _node(st, "trust_checks")["status"] == "done", _node(st, "trust_checks")
    checks = {t["check"]: t for t in st["trust_checks"]}
    assert checks[CLAIMS_CHECK]["passed"] and "unsupported-claim rate 0" in checks[CLAIMS_CHECK]["detail"]
    with database().session() as s:
        snap = s.get(M.SimulationRun, st["run_id"]).payload["trust_status"]
    rep = c.get(f"{V1}/reports/{st['report_id']}").json()
    assert rep["trust_review"]["passed"] is True and rep["trust_review"]["unsupported_claim_rate"] == 0
    sec13 = rep["sections"][12]["html"]
    if snap["benchmark"]:
        b = snap["benchmark"]
        assert f"{b['mae_pts']:g} points over {b['questions']} of {b['questions_total']} questions" in sec13
    else:
        assert trust.NO_BENCHMARK in sec13
    assert "rubric " + snap["rubric_version"] in rep["sections"][5]["html"]
    html = c.get(f"{V1}/reports/{st['report_id']}/download").text
    assert "Trust Agent review passed" in html and "Not final" not in html


def test_an_injected_number_fails_the_node_and_the_report_is_not_final(monkeypatch):
    from services.reporting import report as R
    real = R.build_report
    monkeypatch.setattr(R, "build_report", lambda run: real(run).replace(
        "<h2>1. Executive summary</h2>", "<h2>1. Executive summary</h2><p>Stated intent will reach 777.7% next year.</p>", 1))
    st = _pipeline()
    node = _node(st, "trust_checks")
    assert st["status"] == "completed" and node["status"] == "failed" and CLAIMS_CHECK in node["detail"]
    claim = next(t for t in st["trust_checks"] if t["check"] == CLAIMS_CHECK)
    assert not claim["passed"] and "777.7" in claim["detail"]
    assert any("not final" in w for w in st["warnings"])
    rep = c.get(f"{V1}/reports/{st['report_id']}").json()
    assert rep["trust_review"]["passed"] is False and "claims" in rep["trust_review"]["failed_checks"]
    assert any(u["value"] == 777.7 for u in rep["trust_review"]["unsupported_claims"])
    html = c.get(f"{V1}/reports/{st['report_id']}/download").text
    assert html.index("Not final: this report failed the Trust Agent review") < html.index("<section>")


def test_a_raising_trust_agent_is_never_a_pass(monkeypatch):
    agent = types.ModuleType("services.trust.agent")

    def review_run(*a, **k):
        raise RuntimeError("boom")
    agent.review_run = review_run
    monkeypatch.setitem(sys.modules, "services.trust.agent", agent)
    st = _pipeline()
    assert _node(st, "trust_checks")["status"] == "failed"
    assert any(t["check"] == "Trust Agent review" and "Trust Agent error" in t["detail"] for t in st["trust_checks"])
    rep = c.get(f"{V1}/reports/{st['report_id']}").json()
    assert rep["trust_review"] is None
    assert "Not reviewed" in c.get(f"{V1}/reports/{st['report_id']}/download").text


def test_reports_outside_the_pipeline_are_reviewed_too():
    from services.api.tests.test_api_v1 import ok, ready_study
    sid = ready_study(n=10)
    rid = ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}), 202)["id"]
    rep = ok(c.post(f"{V1}/runs/{rid}/reports"), 201)
    assert rep["trust_review"] is not None and rep["trust_review"]["version"]
    assert c.get(f"{V1}/reports/{rep['id']}").json()["trust_review"] == rep["trust_review"]


def test_benchmark_check_follows_the_measured_benchmark():
    from services.api.tests.test_api_v1 import ok, ready_study
    sid = ready_study(n=10)
    rid = ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}), 202)["id"]
    name = "No confidence label above moderate without a measured benchmark"
    bm = {"benchmark": {"mae_pts": 8.8, "questions": 13, "questions_total": 24, "within_moe": 2}}
    with database().session() as s:
        for row in s.query(M.ScenarioResult).filter_by(run_id=rid):
            row.confidence = {**row.confidence, "label": "higher"}
        s.flush()
        without = {c.check: c for c in trust_checks(s, rid, {"benchmark": None})}
        with_bm = {c.check: c for c in trust_checks(s, rid, bm)}
    assert not without[name].passed and "no measured hold-out benchmark" in without[name].detail
    assert with_bm[name].passed and "MAE 8.8 points over 13 questions" in with_bm[name].detail


def test_adapter_uses_m2_review_run_when_present(monkeypatch):
    agent = types.ModuleType("services.trust.agent")
    agent.review_run = lambda result, report_html=None, evaluation=None: {"version": "trust-agent-2", "passed": True,
                                                                           "checks": [], "failed_checks": []}
    monkeypatch.setitem(sys.modules, "services.trust.agent", agent)
    assert trust.review({"variants": []}, "<p>x</p>", {})["version"] == "trust-agent-2"


def test_adapter_fallback_normalises_claims_audit():
    import json
    from services.api.app.main import DEMO
    demo = json.loads(DEMO.read_text(encoding="utf-8"))
    r = trust.review(demo, "<p>Stated intent was 123,456 percent.</p>", {})
    assert r["status"] == "failed" and "claims" in r["failed_checks"] and "validation_status" in r["failed_checks"]
    assert [x["id"] for x in r["checks"]] == ["provenance", "uncertainty", "validation_status", "claims"]
    assert all({"id", "check", "passed", "detail", "problems"} <= set(x) for x in r["checks"])
    assert r["claims"]["unsupported_count"] >= 1 and r["unsupported_claim_rate"] > 0


def test_benchmark_text_with_and_without_a_benchmark():
    assert trust.benchmark_text({"benchmark": None}) == trust.NO_BENCHMARK
    t = trust.benchmark_text({"benchmark": {"mae_pts": 8.8, "questions": 13, "questions_total": 24, "within_moe": 2,
                                            "n_agents": 400}})
    assert "8.8 points over 13 of 24 questions, 2 inside" in t and "400 simulated agents" in t
    assert "no accuracy figure is claimed" in t
