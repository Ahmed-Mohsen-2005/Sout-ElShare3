"""M1-06 control room: pause / resume / step (event or round) / replay / seek over run events, and snapshots."""
import json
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
    set_database(Database(f"sqlite:///{tmp_path / 'ctl.sqlite'}").migrate())
    yield
    set_database(None)


@pytest.fixture()
def run():
    sid = ready_study(n=10)
    return ok(c.get(f"{V1}/runs/{ok(c.post(f'{V1}/studies/{sid}/runs', json={'engine': 'rules'}), 202)['id']}"))


def drain(rid, pb):
    text = c.get(f"{V1}/runs/{rid}/playback/{pb}/events", params={"close_when_idle": True}).text
    return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]


def ctl(rid, pb, **body):
    return ok(c.post(f"{V1}/runs/{rid}/playback/{pb}", json=body))


def test_paused_session_sends_nothing_until_stepped(run):
    rid = run["id"]
    st = ok(c.post(f"{V1}/runs/{rid}/playback", json={"paused": True}), 201)
    pb = st["session_id"]
    assert st["state"] == "paused" and st["cursor"] == -1 and st["latest_seq"] > 0
    assert drain(rid, pb) == []
    ctl(rid, pb, action="step", steps=3)
    got = drain(rid, pb)
    assert [e["seq"] for e in got] == [0, 1, 2]
    assert ok(c.get(f"{V1}/runs/{rid}/playback/{pb}"))["cursor"] == 2


def test_step_by_round_stops_after_the_next_round(run):
    rid = run["id"]
    pb = ok(c.post(f"{V1}/runs/{rid}/playback", json={"paused": True}), 201)["session_id"]
    ctl(rid, pb, action="step", steps=1, unit="round")
    got = drain(rid, pb)
    assert got[-1]["type"] == "round_completed" and got[-1]["round_number"] == 0
    assert sum(e["type"] == "agent_reacted" for e in got) == 10  # one round of 10 agents


def test_resume_plays_to_the_end_and_replay_starts_over(run):
    rid = run["id"]
    st = ok(c.post(f"{V1}/runs/{rid}/playback", json={"speed": 10000}), 201)
    pb = st["session_id"]
    first = drain(rid, pb)
    assert first[0]["type"] == "run_started" and first[-1]["type"] == "run_completed" and len(first) == st["latest_seq"] + 1
    ctl(rid, pb, action="replay")
    assert [e["seq"] for e in drain(rid, pb)] == [e["seq"] for e in first]
    ctl(rid, pb, action="seek", seq=first[-3]["seq"])
    assert len(drain(rid, pb)) == 2
    ctl(rid, pb, action="pause")
    ctl(rid, pb, action="replay")
    assert ok(c.get(f"{V1}/runs/{rid}/playback/{pb}"))["state"] == "playing"
    assert c.post(f"{V1}/runs/{rid}/playback/{pb}", json={"action": "seek"}).status_code == 422
    assert c.get(f"{V1}/runs/{rid}/playback/pb-nope").status_code == 404


def test_snapshot_returns_one_round_of_one_scenario(run):
    rid, sc = run["id"], run["scenario_ids"][1]
    snap = ok(c.get(f"{V1}/runs/{rid}/snapshot", params={"scenario_id": sc, "round_number": 2}))
    assert snap["round_number"] == 2 and len(snap["agents"]) == 10 and snap["stats"]["scenario_id"] == sc
    assert all(a["reason"] for a in snap["agents"])
    assert c.get(f"{V1}/runs/{rid}/snapshot", params={"scenario_id": sc, "round_number": 9}).status_code == 404
    assert c.get(f"{V1}/runs/{rid}/snapshot", params={"scenario_id": "x", "round_number": 0}).status_code == 404
