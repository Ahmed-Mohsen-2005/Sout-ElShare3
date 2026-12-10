"""M1-15 Experiment Optimizer: ranked, explained candidates from run uncertainty; runs only after approval."""
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app.api.v1.deps import set_database
from services.api.app.db import Database
from services.api.app.main import app
from services.api.tests.test_api_v1 import V1, ok, ready_study

c = TestClient(app)


@pytest.fixture(autouse=True)
def db(tmp_path):
    set_database(Database(f"sqlite:///{tmp_path / 'opt.sqlite'}").migrate())
    yield
    set_database(None)


@pytest.fixture()
def done():
    sid = ready_study(n=40)
    rid = ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}), 202)["id"]
    return sid, rid


def test_candidates_are_ranked_explained_and_honest(done):
    sid, rid = done
    p = ok(c.get(f"{V1}/runs/{rid}/next-test"))
    cands = p["candidates"]
    runnable = [x for x in cands if x["runnable"]]
    assert cands[: len(runnable)] == runnable  # runnable first
    assert [x["score"] for x in runnable] == sorted((x["score"] for x in runnable), reverse=True)
    assert p["recommended"] == (runnable[0]["id"] if runnable else None)
    assert all(x["reasoning"] and x["score_method"] and x["expected_effect"] for x in cands)
    pilot = next(x for x in cands if x["kind"] == "real_world_pilot")
    assert pilot["runnable"] is False and "not reducible by simulation" in pilot["score_method"]
    for x in cands:
        if x["kind"] == "price_point":
            assert "derived" in x["scenario"]["name"] and "uncalibrated" in x["reasoning"]
        if x["kind"] == "larger_sample":
            assert x["sample_size"] > 40


def test_nothing_runs_without_approval_and_real_world_tests_cannot_run(done):
    sid, rid = done
    before = len(ok(c.get(f"{V1}/studies/{sid}/scenarios")))
    ok(c.get(f"{V1}/runs/{rid}/next-test"))
    assert len(ok(c.get(f"{V1}/studies/{sid}/scenarios"))) == before  # proposing changes nothing
    assert c.post(f"{V1}/runs/{rid}/next-test/approve", json={"candidate_id": "real_world_pilot"}).status_code == 409
    assert c.post(f"{V1}/runs/{rid}/next-test/approve", json={"candidate_id": "nope"}).status_code == 404


def test_approving_a_candidate_queues_a_run_that_completes(done):
    sid, rid = done
    p = ok(c.get(f"{V1}/runs/{rid}/next-test"))
    if not p["recommended"]:
        pytest.skip("no runnable candidate for this seed")
    cand = next(x for x in p["candidates"] if x["id"] == p["recommended"])
    new = ok(c.post(f"{V1}/runs/{rid}/next-test/approve", json={"candidate_id": cand["id"], "engine": "rules", "approved_by": "u1"}), 202)
    run = ok(c.get(f"{V1}/runs/{new['id']}"))
    assert run["status"] == "completed" and run["seed"] == 7
    if cand["scenario"]:
        assert len(run["scenario_ids"]) == 4
    if cand["sample_size"]:
        assert run["sample_size"] == cand["sample_size"]
