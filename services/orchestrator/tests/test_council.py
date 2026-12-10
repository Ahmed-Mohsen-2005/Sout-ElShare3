"""M1-14 Adversarial Consumer Council: lenses from stored evidence, never segments, LLM cannot add numbers."""
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app.api.v1.deps import set_database
from services.api.app.db import Database
from services.api.app.main import app
from services.api.tests.test_api_v1 import V1, ok, ready_study
from services.llm import FakeProvider, set_provider
from services.orchestrator.council import LENSES

c = TestClient(app)


@pytest.fixture(autouse=True)
def db(tmp_path):
    set_database(Database(f"sqlite:///{tmp_path / 'council.sqlite'}").migrate())
    yield
    set_database(None)
    set_provider(None)


@pytest.fixture()
def run_id():
    sid = ready_study(n=40)
    return ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}), 202)["id"]


def test_council_reviews_the_strongest_scenario_through_every_lens(run_id):
    rep = ok(c.get(f"{V1}/runs/{run_id}/council"))
    assert [x["lens"] for x in rep["lenses"]] == list(LENSES)
    assert all(x["is_population_segment"] is False and x["evidence"] and x["worded_by"] == "rules" for x in rep["lenses"])
    summary = ok(c.get(f"{V1}/runs/{run_id}/summary"))
    best = max(summary["scenario_results"], key=lambda r: r["measures"]["stated_intent_pct"]["value"])
    assert rep["scenario_reviewed"] == best["scenario_id"]
    assert rep["failure_conditions"] and rep["disproving_experiments"] and rep["unanswered_questions"]
    assert any("benchmark" in x for x in rep["contradictory_evidence"])
    assert "not measured segments" in rep["note"]
    pcts = [o["pct"] for o in rep["strongest_objections"]]
    assert pcts == sorted(pcts, reverse=True) and all(0 <= p <= 100 for p in pcts)


def test_llm_wording_with_a_new_number_is_discarded(run_id, monkeypatch):
    from services.orchestrator import council
    monkeypatch.setattr("services.simulation.simulate.llm_available", lambda: True)
    calls = []

    def wording(model, user, fmt):
        calls.append(user)
        # first lens: invents "73%"; others: number-free rewording
        return {"argument": "Most people would pay 73% more." if len(calls) == 1 else "Simulated agents push back on this."}
    set_provider(FakeProvider(wording))
    from services.api.app.api.v1.deps import database
    import asyncio
    with database().session() as s:
        rep = asyncio.run(council.convene(s, run_id, use_llm=True))
    assert rep.lenses[0].worded_by == "rules" and "73" not in rep.lenses[0].argument
    assert all(x.worded_by == "llm" for x in rep.lenses[1:]) and rep.llm_usage["llm_calls"] == len(LENSES)


def test_council_needs_a_completed_run():
    from services.api.app.api.v1.runs import _queue
    from services.api.app.api.v1.deps import database
    rid = _queue(database(), {"engine": "rules"}, None, ["sc-1"], 5, 3, 7, "rules", 1)
    assert c.get(f"{V1}/runs/{rid}/council").status_code == 409
