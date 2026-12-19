"""M1-07 orchestrator: brief -> design -> stop at approval; resume -> run -> analysis -> trust checks -> report."""
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app import schemas as S
from services.api.app.api.v1 import runner
from services.api.app.api.v1.deps import set_database
from services.api.app.db import Database
from services.api.app.main import app

c = TestClient(app)
IDEA = "Grocery delivery app in Mansoura for families: delivery fee 10 EGP or 5 EGP per order?"


@pytest.fixture(autouse=True, params=["graph", "plain"])
def db(tmp_path, request, monkeypatch):
    """Every pipeline test runs on the LangGraph graph (M1-16) and on the plain driver: same behaviour."""
    monkeypatch.setenv("SES_ORCHESTRATOR", request.param)
    set_database(Database(f"sqlite:///{tmp_path / 'p.sqlite'}").migrate())
    yield
    set_database(None)
    runner.set_executor(None)


def test_pipeline_stops_at_approval_then_runs_to_a_report():
    st = c.post("/api/v1/pipeline", json={"text": IDEA}).json()
    sid = st["study_id"]
    nodes = {n["node"]: n["status"] for n in st["nodes"]}
    assert st["status"] == "awaiting_approval" and [n["node"] for n in st["nodes"]] == S.PIPELINE_NODES
    assert nodes["brief"] == nodes["study_design"] == "done" and nodes["user_approval"] == "waiting"
    assert all(nodes[n] == "pending" for n in S.PIPELINE_NODES[3:])
    assert c.get(f"/api/v1/studies/{sid}").json()["status"] == "designed"  # proposed, not approved
    assert len(c.get(f"/api/v1/studies/{sid}/scenarios").json()) == 2
    assert c.get(f"/api/v1/studies/{sid}/audience").json()["filters"]["governorate"] == "dakahlia"

    assert c.post(f"/api/v1/pipeline/{sid}/resume", json={"engine": "rules"}).status_code == 409  # not approved
    c.post(f"/api/v1/studies/{sid}/approve", json={"approved_by": "u1"})
    assert c.post(f"/api/v1/pipeline/{sid}/resume", json={"engine": "rules"}).status_code == 202
    done = c.get(f"/api/v1/pipeline/{sid}").json()
    assert done["status"] == "completed" and all(n["status"] == "done" for n in done["nodes"])
    assert done["run_id"] and done["report_id"]
    checks = {t["check"]: t["passed"] for t in done["trust_checks"]}
    assert checks["Every persona fact has a status and a source"]
    assert checks["Actual purchases are empty (no real sales data loaded)"]
    assert checks["No confidence label above moderate without a measured benchmark"]
    assert checks["Every number in the report traces to a stored result"]  # Trust Agent claim check (issue #77)
    assert len(c.get(f"/api/v1/reports/{done['report_id']}").json()["sections"]) == 15
    assert c.post(f"/api/v1/pipeline/{sid}/resume").status_code == 409  # already completed


def test_missing_information_keeps_the_gate_closed():
    st = c.post("/api/v1/pipeline", json={"text": "فكرة مشروع جديد"}).json()
    gate = next(n for n in st["nodes"] if n["node"] == "user_approval")
    assert st["status"] == "awaiting_approval" and "blocked" in gate["detail"]
    assert any("No scenario could be proposed" in w for w in st["warnings"])
    assert c.post(f"/api/v1/studies/{st['study_id']}/approve").status_code == 409


def test_failed_run_marks_the_simulation_nodes_failed():
    async def boom(request, progress):
        raise RuntimeError("engine down")
    runner.set_executor(boom)
    sid = c.post("/api/v1/pipeline", json={"text": IDEA}).json()["study_id"]
    c.post(f"/api/v1/studies/{sid}/approve")
    c.post(f"/api/v1/pipeline/{sid}/resume", json={"engine": "rules"})
    st = c.get(f"/api/v1/pipeline/{sid}").json()
    nodes = {n["node"]: n for n in st["nodes"]}
    assert st["status"] == "failed" and nodes["individual_simulation"]["status"] == "failed"
    assert "engine down" in nodes["population_sampling"]["detail"] and nodes["decision_report"]["status"] == "pending"


def test_graph_has_the_blueprint_edges():
    from services.orchestrator.graph import graph
    g = graph().get_graph()
    edges = {(e.source, e.target) for e in g.edges}
    assert {("brief", "study_design"), ("study_design", "user_approval"), ("user_approval", "simulation"),
            ("user_approval", "__end__"), ("simulation", "statistical_analysis"), ("simulation", "__end__"),
            ("statistical_analysis", "trust_checks"), ("trust_checks", "decision_report")} <= edges
