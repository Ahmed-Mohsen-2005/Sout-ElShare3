"""M1-04 /api/v1: one or more tests per endpoint group, on the rules engine and a temporary database."""
import json
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app.api.v1.deps import set_database
from services.api.app.db import Database
from services.api.app.main import app

c = TestClient(app)
V1 = "/api/v1"
OFFER = {"product": "Grocery delivery app", "category": "food", "price": 10, "unit": "per_purchase",
         "purchases_per_month": 4, "channel": "online"}


@pytest.fixture(autouse=True)
def db(tmp_path):
    set_database(Database(f"sqlite:///{tmp_path / 'v1.sqlite'}").migrate())
    yield
    set_database(None)


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json() if r.content and r.headers.get("content-type", "").startswith("application/json") else r


def new_study(**kw):
    return ok(c.post(f"{V1}/studies", json={"title": "Delivery fee", "business_problem": "Which delivery fee should we launch with?",
                                            "objective": "choose a fee", **kw}), 201)


def ready_study(n=30):
    """Study with audience, three scenarios, an approved design."""
    st = new_study()
    sid = st["id"]
    ok(c.post(f"{V1}/studies/{sid}/audience", json={"filters": {"governorate": "dakahlia"}, "target_sample_size": n}), 201)
    ok(c.post(f"{V1}/studies/{sid}/scenarios", json={"name": "10 EGP", "offer": OFFER}), 201)
    ok(c.post(f"{V1}/studies/{sid}/scenarios", json={"name": "5 EGP", "offer": {**OFFER, "price": 5}}), 201)
    ok(c.post(f"{V1}/studies/{sid}/scenarios", json={"name": "Promo 30% off", "offer": {**OFFER, "list_price": 10, "discount_pct": 30}}), 201)
    ok(c.post(f"{V1}/studies/{sid}/design", json={"research_questions": ["Which fee?"], "hypotheses": [{"text": "A lower fee raises intent"}],
                                                   "proposed_sample_size": n, "sample_size_rationale": "demo"}))
    ok(c.post(f"{V1}/studies/{sid}/approve", json={"approved_by": "u1"}))
    return sid


# ------------------------------------------------------------------ studies CRUD
def test_study_crud():
    st = new_study()
    assert st["status"] == "draft"
    assert [x["id"] for x in ok(c.get(f"{V1}/studies"))] == [st["id"]]
    assert ok(c.patch(f"{V1}/studies/{st['id']}", json={"title": "New"}))["title"] == "New"
    ok(c.delete(f"{V1}/studies/{st['id']}"), 204)
    assert c.get(f"{V1}/studies/{st['id']}").status_code == 404
    assert c.post(f"{V1}/studies", json={"title": "x"}).status_code == 422  # schema-validated


# ------------------------------------------------------------------ design and approval gate
def test_run_needs_an_approved_design_and_edits_withdraw_approval():
    sid = new_study()["id"]
    assert c.post(f"{V1}/studies/{sid}/approve").status_code == 409  # no design yet
    assert c.post(f"{V1}/studies/{sid}/runs", json={}).status_code == 409  # not approved
    sid = ready_study()
    assert ok(c.get(f"{V1}/studies/{sid}"))["status"] == "approved"
    design = ok(c.get(f"{V1}/studies/{sid}/design"))
    assert design["approved_by"] == "u1" and design["hypotheses"][0]["label"] == "proposed hypothesis"
    edited = ok(c.patch(f"{V1}/studies/{sid}", json={"objective": "changed"}))
    assert edited["status"] == "designed" and edited["design"]["approved_at"] is None
    assert c.post(f"{V1}/studies/{sid}/runs", json={}).status_code == 409


def test_missing_information_blocks_approval():
    brief = {"study_name": "x", "business_problem": "x", "product_service": "x", "category": "food",
             "primary_decision": "price", "missing_information": ["target price"]}
    sid = new_study(brief=brief)["id"]
    ok(c.post(f"{V1}/studies/{sid}/design", json={"research_questions": [], "hypotheses": [], "proposed_sample_size": 50,
                                                   "sample_size_rationale": "x"}))
    r = c.post(f"{V1}/studies/{sid}/approve")
    assert r.status_code == 409 and "target price" in r.text


# ------------------------------------------------------------------ audience and population
def test_unsupported_filters_are_rejected_not_approximated():
    sid = new_study()["id"]
    r = c.post(f"{V1}/studies/{sid}/audience", json={"filters": {"governorate": "cairo", "age_min": 30}})
    assert r.status_code == 422 and "age_min" in r.text
    aud = ok(c.post(f"{V1}/studies/{sid}/audience", json={"filters": {"governorate": "cairo", "area": "urban"}}), 201)
    assert aud["source_versions"]["data/processed"].startswith("processed@")
    assert any("national targets" in w for w in aud["coverage_warnings"])
    assert ok(c.get(f"{V1}/studies/{sid}/audience"))["id"] == aud["id"]


def test_population_coverage_and_preview():
    cov = ok(c.get(f"{V1}/population/coverage"))
    assert {d["file"] for d in cov["datasets"]} >= {"data/processed/hiecs.json", "data/processed/cpi.json"}
    assert cov["supported_filters"] == ["governorate", "area"]
    pv = ok(c.post(f"{V1}/population/preview", json={"filters": {"governorate": "egypt"}, "sample_size": 40}))
    assert pv["n"] == 40 and sum(pv["composition"]["area"].values()) == 40 and pv["simulated"] is True
    assert len(pv["personas"]) == 10 and all(f["source"] for f in pv["personas"][0]["facts"])
    assert c.post(f"{V1}/population/preview", json={"filters": {"gender": "female"}}).status_code == 422


# ------------------------------------------------------------------ scenarios
def test_scenarios_record_what_changed_against_the_baseline():
    sid = ready_study()
    scs = ok(c.get(f"{V1}/studies/{sid}/scenarios"))
    assert [s["is_baseline"] for s in scs] == [True, False, False]
    assert scs[1]["changed_variables"] == {"price": 5.0} and scs[1]["baseline_id"] == scs[0]["id"]
    assert scs[2]["offer"]["price"] == 7.0 and set(scs[2]["changed_variables"]) == {"price", "list_price", "discount_pct"}
    r = c.post(f"{V1}/studies/{sid}/scenarios", json={"name": "bad", "offer": {**OFFER, "discount_pct": 10}})
    assert r.status_code == 422  # a discount needs a list price


# ------------------------------------------------------------------ runs, events, analytics, reports
def test_full_flow_from_study_to_report():
    sid = ready_study(n=30)
    queued = ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules", "seed": 7}), 202)
    assert queued["status"] == "queued"
    rid = queued["id"]
    run = ok(c.get(f"{V1}/runs/{rid}"))  # TestClient finishes background tasks before returning
    assert run["status"] == "completed" and run["started_at"] and run["completed_at"]
    assert run["status"] == "completed" and run["simulated"] is True and run["study_id"] == sid
    assert run["versions"]["dataset"].startswith("processed@") and len(run["scenario_ids"]) == 3
    assert ok(c.get(f"{V1}/runs/{rid}"))["id"] == rid
    assert len(ok(c.get(f"{V1}/studies/{sid}/personas"))) == 30
    assert c.post(f"{V1}/runs/{rid}/cancel").status_code == 409  # already completed

    ev = ok(c.get(f"{V1}/runs/{rid}/events"))
    assert ev.headers["content-type"].startswith("text/event-stream")
    events = [json.loads(line[6:]) for line in ev.text.splitlines() if line.startswith("data: ")]
    assert events[0]["type"] == "run_started" and events[-1]["type"] == "run_completed"
    assert sum(e["type"] == "round_completed" for e in events) == 3 * 4
    assert sum(e["type"] == "agent_reacted" for e in events) == 3 * 4 * 30  # per agent, per round, per scenario
    resumed = ok(c.get(f"{V1}/runs/{rid}/events", headers={"Last-Event-ID": str(events[-2]["seq"])}))
    assert resumed.text.count("data: ") == 1

    sm = ok(c.get(f"{V1}/runs/{rid}/summary"))
    assert len(sm["scenario_results"]) == 3 and sm["recommendations"] and sm["data_provenance"]
    assert sm["scenario_results"][0]["measures"]["actual_purchases"]["status"] == "missing"
    segs = ok(c.get(f"{V1}/runs/{rid}/segments", params={"scenario_id": run["scenario_ids"][0]}))
    assert segs and all(s["segment_key"] != "all" and "=" in s["segment_key"] for s in segs)
    pr = ok(c.get(f"{V1}/runs/{rid}/pricing"))
    assert pr["acceptance_curve"] and len(pr["willingness_to_pay"]) == 3
    objs = ok(c.get(f"{V1}/runs/{rid}/objections"))
    assert all(o["key"] != "none" and 0 <= o["pct"] <= 100 for o in objs)
    soc = ok(c.get(f"{V1}/runs/{rid}/social"))
    assert soc["edges"] and soc["graph_status"] == "assumption" and len(soc["rounds"]) == 12
    graph = ok(c.get(f"{V1}/runs/{rid}/evidence"))
    kinds = {n["kind"] for n in graph["nodes"]}
    assert {"business_question", "population", "data_source", "scenario", "model_output", "assumption"} <= kinds
    ids = {n["id"] for n in graph["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in graph["edges"])

    rep = ok(c.post(f"{V1}/runs/{rid}/reports"), 201)
    assert [s["number"] for s in rep["sections"]] == list(range(1, 16))
    assert ok(c.get(f"{V1}/reports/{rep['id']}"))["run_id"] == rid
    html = c.get(f"{V1}/reports/{rep['id']}/download")
    assert html.status_code == 200 and "Not a survey of real people" in html.text
    from services.reporting import pdf  # 200 PDF where WeasyPrint and Pango exist, else 501 naming the reason (#86)
    got = c.get(f"{V1}/reports/{rep['id']}/download", params={"format": "pdf"})
    assert (got.status_code, got.headers["content-type"]) == (200, "application/pdf") if pdf.available()[0] else \
        got.status_code == 501 and "Print to PDF" in got.json()["detail"]


def test_run_is_reproducible_with_the_same_seed():
    sid = ready_study(n=25)
    a = ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules", "seed": 3}), 202)
    b = ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules", "seed": 3}), 202)
    ra = ok(c.get(f"{V1}/runs/{a['id']}/summary"))["scenario_results"]
    rb = ok(c.get(f"{V1}/runs/{b['id']}/summary"))["scenario_results"]
    assert [x["measures"] for x in ra] == [x["measures"] for x in rb]


def test_scenarios_the_engine_cannot_vary_are_refused():
    sid = ready_study()
    ok(c.post(f"{V1}/studies/{sid}/scenarios", json={"name": "Other product", "offer": {**OFFER, "product": "Pharmacy"}}), 201)
    r = c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"})
    assert r.status_code == 422 and "product" in r.text


# ------------------------------------------------------------------ trust
def test_trust_overview_reports_the_measured_benchmark(monkeypatch=None):
    """The summary states M2's measured hold-out result, never a stale "not measured"."""
    t = ok(c.get(f"{V1}/trust/overview"))
    assert t["benchmarks"] > 0 and "hold-out benchmark error" in t["benchmark_status"] and "/trust/center" in t["benchmark_status"]
    assert "not yet measured" not in t["benchmark_status"]
    assert any("Accuracy against real answers is modest" in x for x in t["known_limitations"])
    assert "capped at" in t["confidence_rubric"]
    assert c.get(f"{V1}/trust/benchmarks/nope").status_code == 404


def test_post_evaluations_runs_the_m2_benchmark(monkeypatch):
    from services.trust import evaluation
    seen = {}
    monkeypatch.setattr(evaluation, "run", lambda **kw: seen.update(kw) or {"headline": {"mean_absolute_error": 0.09}})
    r = c.post(f"{V1}/trust/evaluations")
    assert r.status_code == 200 and r.json()["headline"]["mean_absolute_error"] == 0.09 and seen["store"] is False


def test_every_v1_endpoint_is_in_openapi():
    paths = app.openapi()["paths"]
    for p in ["/api/v1/studies", "/api/v1/studies/{study_id}/runs", "/api/v1/runs/{run_id}/evidence",
              "/api/v1/trust/overview", "/api/v1/reports/{report_id}/download", "/api/v1/population/preview"]:
        assert p in paths
