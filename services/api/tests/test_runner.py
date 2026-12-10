"""M1-05 run lifecycle: async execution, live persisted events, failure inspection, retry, cancel, recovery."""
import asyncio
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app.api.v1 import runner
from services.api.app.api.v1.deps import set_database
from services.api.app.api.v1.runs import _events_after, _queue
from services.api.app.db import Database
from services.api.app.db import models as M
from services.api.app.main import app
from services.api.tests.test_api_v1 import V1, ok, ready_study

c = TestClient(app)


@pytest.fixture(autouse=True)
def db(tmp_path):
    d = Database(f"sqlite:///{tmp_path / 'runs.sqlite'}").migrate()
    set_database(d)
    yield d
    set_database(None)
    runner.set_executor(None)


def _status(db, rid):
    with db.session() as s:
        return s.get(M.SimulationRun, rid).status


def test_failed_run_keeps_its_error_and_can_be_retried(db):
    async def boom(request, progress):
        progress({"type": "population_built", "n": 25})
        raise RuntimeError("Every LLM call failed")
    runner.set_executor(boom)
    sid = ready_study(n=25)
    rid = ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}), 202)["id"]
    run = ok(c.get(f"{V1}/runs/{rid}"))
    assert run["status"] == "failed" and run["error"]["message"] == "Every LLM call failed" and run["error"]["retryable"]
    events, _ = _events_after(db, rid, -1)
    assert [e.type for e in events] == ["run_started", "log", "run_failed"]
    assert c.post(f"{V1}/runs/{rid}/cancel").status_code == 409

    runner.set_executor(None)  # the real engine
    new = ok(c.post(f"{V1}/runs/{rid}/retry"), 202)
    assert new["id"] != rid and new["seed"] == run["seed"] and new["scenario_ids"] == run["scenario_ids"]
    assert ok(c.get(f"{V1}/runs/{new['id']}"))["status"] == "completed"
    with db.session() as s:
        assert s.get(M.SimulationRun, new["id"]).request["_retry_of"] == rid
    assert c.post(f"{V1}/runs/{new['id']}/retry").status_code == 409  # completed runs are not retried


def test_events_are_persisted_while_the_run_executes(db):
    seen = {}

    async def slow(request, progress):
        progress({"type": "population_built", "n": 5})
        await asyncio.sleep(0.05)
        events, status = _events_after(db, rid, -1)  # a client polling now sees progress already
        seen["types"], seen["status"] = [e.type for e in events], status
        raise RuntimeError("stop here")
    runner.set_executor(slow)
    rid = _queue(db, {"engine": "rules"}, None, ["sc-1"], 5, 3, 7, "rules", 1)
    assert _status(db, rid) == "queued"
    asyncio.run(runner.execute(db, rid))
    assert seen == {"types": ["run_started", "log"], "status": "running"}


def test_cancel_stops_a_running_run(db):
    async def forever(request, progress):
        await asyncio.sleep(30)
    runner.set_executor(forever)
    rid = _queue(db, {"engine": "rules"}, None, ["sc-1"], 5, 3, 7, "rules", 1)

    async def go():
        task = runner.start(db, rid)
        await asyncio.sleep(0.05)
        assert _status(db, rid) == "running"
        assert runner.cancel(db, rid)
        await asyncio.gather(task, return_exceptions=True)
    asyncio.run(go())
    assert _status(db, rid) == "cancelled"
    events, _ = _events_after(db, rid, -1)
    assert events[-1].type == "run_cancelled"
    assert not runner.cancel(db, rid)


def test_queued_run_can_be_cancelled_before_it_starts(db):
    rid = _queue(db, {"engine": "rules"}, None, ["sc-1"], 5, 3, 7, "rules", 1)
    assert runner.cancel(db, rid) and _status(db, rid) == "cancelled"


def test_runs_left_running_by_a_stopped_server_are_marked_failed(db):
    rid = _queue(db, {"engine": "rules"}, None, ["sc-1"], 5, 3, 7, "rules", 1)
    with db.session() as s:
        s.get(M.SimulationRun, rid).status = "running"
    assert runner.recover_interrupted(db) == 1
    run = ok(c.get(f"{V1}/runs/{rid}"))
    assert run["status"] == "failed" and run["error"]["type"] == "Interrupted" and run["error"]["retryable"]


def test_sse_stream_ends_after_the_final_event(db):
    sid = ready_study(n=20)
    rid = ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}), 202)["id"]
    text = c.get(f"{V1}/runs/{rid}/events").text
    assert text.rstrip().endswith("}") and "event: run_completed" in text
