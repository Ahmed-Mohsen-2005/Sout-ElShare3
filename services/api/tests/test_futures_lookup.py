"""Legacy-run lookup and the Parallel Egypt endpoint (for the web app's run picker and Scenario Lab)."""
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


@pytest.fixture()
def run(tmp_path):
    set_database(Database(f"sqlite:///{tmp_path / 'f.sqlite'}").migrate())
    sid = ready_study(n=30)
    yield ok(c.get(f"{V1}/runs/{ok(c.post(f'{V1}/studies/{sid}/runs', json={'engine': 'rules'}), 202)['id']}"))
    set_database(None)


def test_legacy_id_maps_to_the_v1_run(run):
    from services.api.app.api.v1.deps import database
    from services.api.app.db import models as M
    with database().session() as s:
        legacy_id = s.get(M.SimulationRun, run["id"]).legacy_run_id
    assert ok(c.get(f"{V1}/legacy-runs/{legacy_id}/run"))["id"] == run["id"]
    assert c.get(f"{V1}/legacy-runs/999999/run").status_code == 404


def test_parallel_egypt_futures_are_labelled_hypothetical(run):
    r = ok(c.post(f"{V1}/runs/{run['id']}/futures", json={"futures": ["higher_price_pressure", "better_delivery"],
                                                         "repeats": 1, "sensitivity": False}))
    assert r["label"] == "hypothetical, not a forecast" and "not forecasts" in r["disclaimer"]
    assert [f["future"] for f in r["futures"]] == ["baseline", "higher_price_pressure", "better_delivery"]
    assert all(f["status"] == "assumption" for f in r["futures"][1:]) and r["futures"][0]["status"] == "derived"
    assert r["observed_data"]["data_provenance"]  # the observed data stays the same and is reported separately
    assert c.post(f"{V1}/runs/{run['id']}/futures", json={"futures": ["alien_invasion"]}).status_code == 422


def test_council_states_the_measured_benchmark(run):
    rep = ok(c.get(f"{V1}/runs/{run['id']}/council"))
    assert any("hold-out benchmark error" in x for x in rep["contradictory_evidence"])
    assert not any("no hold-out benchmark has been run" in x for x in rep["contradictory_evidence"])
