"""Issue #81 / F17, F20: one run store. GET /api/v1/runs lists every run of the organisation; legacy /api/study
writes only to the v1 store; /api/runs* read from it (integer ids kept) and still read old sqlite-only rows."""
import json
import os
import sqlite3

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app import main
from services.api.app.api.v1 import runs as runs_api
from services.api.app.api.v1.deps import database, set_database
from services.api.app.db import Database, allocate_legacy_id, run_title
from services.api.app.main import app
from services.api.tests.test_api_v1 import V1, ok, ready_study

c = TestClient(app)
FIELDS = {"id", "legacy_run_id", "study_id", "study_title", "title", "product", "status", "engine", "sample_size",
          "rounds", "seed", "scenario_ids", "scenario_names", "created_at", "completed_at", "error", "simulated"}


@pytest.fixture(autouse=True)
def stores(tmp_path, monkeypatch):
    set_database(Database(f"sqlite:///{tmp_path / 'rl.sqlite'}").migrate())
    legacy = tmp_path / "runs.sqlite"
    monkeypatch.setattr(main, "DB", legacy)
    yield legacy
    set_database(None)


def _legacy_row(path, rid, title="Old app | Cairo | 9 vs 4 EGP | n=20 | rules"):
    payload = json.loads(main.DEMO.read_text(encoding="utf-8"))
    with sqlite3.connect(path) as con:
        con.execute("create table if not exists runs (id integer primary key, created real, title text, payload text)")
        con.execute("insert into runs (id, created, title, payload) values (?,?,?,?)", (rid, 1000.0, title, json.dumps(payload)))
    return payload


def _v1_run(n=10):
    sid = ready_study(n=n)
    return ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}), 202), sid


def test_list_has_every_field_newest_first():
    first, sid = _v1_run()
    second, _ = _v1_run()
    r = c.get(f"{V1}/runs")
    rows = r.json()
    assert r.status_code == 200 and r.headers["x-total-count"] == "2"
    assert [x["id"] for x in rows] == [second["id"], first["id"]]
    row = rows[1]
    assert set(row) == FIELDS and row["simulated"] is True and row["status"] == "completed"
    assert row["study_id"] == sid and row["study_title"] and row["engine"] == "rules" and row["sample_size"] == 10
    assert row["scenario_names"] == ["10 EGP", "5 EGP", "Promo 30% off"] and len(row["scenario_ids"]) == 3
    assert isinstance(row["legacy_run_id"], int) and row["title"].endswith("| n=10 | rules")
    assert rows[0]["legacy_run_id"] > rows[1]["legacy_run_id"]  # max(id) is the newest run (current web picker)


def test_each_query_parameter_filters():
    a, sid_a = _v1_run()
    b, _ = _v1_run()
    with database().session() as s:  # a queued run: listed by status, not by the legacy picker
        row = s.get(runs_api.M.SimulationRun, a["id"])
        req = dict(row.request)
    queued = runs_api._queue(database(), req, sid_a, a["scenario_ids"], 10, 3, 7, "rules", 3)
    assert [x["id"] for x in c.get(f"{V1}/runs", params={"limit": 1}).json()] == [queued]
    r = c.get(f"{V1}/runs", params={"limit": 1, "offset": 1})
    assert [x["id"] for x in r.json()] == [b["id"]] and r.headers["x-total-count"] == "3"
    assert {x["id"] for x in c.get(f"{V1}/runs", params={"study_id": sid_a}).json()} == {a["id"], queued}
    r = c.get(f"{V1}/runs", params={"status": "queued"})
    assert [x["id"] for x in r.json()] == [queued] and r.headers["x-total-count"] == "1"
    assert r.json()[0]["legacy_run_id"] is None and "| n=10 | rules" in r.json()[0]["title"]
    r = c.get(f"{V1}/runs", params={"offset": 50})
    assert r.json() == [] and r.headers["x-total-count"] == "3"
    assert c.get(f"{V1}/runs", params={"limit": 0}).status_code == 422
    assert c.get(f"{V1}/runs", params={"status": "nope"}).status_code == 422


def test_organisations_see_only_their_runs(monkeypatch):
    monkeypatch.setenv("SES_AUTH", "on")
    from services.api.tests.test_auth import client, full_study, signup
    ca, cb = client(signup("Org A", "a@a.com")["token"]), client(signup("Org B", "b@b.com")["token"])
    _, rid, _ = full_study(ca)
    assert [x["id"] for x in ca.get(f"{V1}/runs").json()] == [rid]
    assert cb.get(f"{V1}/runs").json() == [] and cb.get(f"{V1}/runs").headers["x-total-count"] == "0"
    assert client().get(f"{V1}/runs").status_code == 401


def test_legacy_study_writes_only_the_v1_store(stores):
    _legacy_row(stores, 3)
    before = sqlite3.connect(stores).execute("select count(*) from runs").fetchone()[0]
    legacy = c.post("/api/study", json={"engine": "rules", "n": 20}).json()
    v1, _ = _v1_run()
    assert sqlite3.connect(stores).execute("select count(*) from runs").fetchone()[0] == before
    assert isinstance(legacy["run_id"], int) and legacy["run_id"] > 3 and legacy["v1_run_id"].startswith("run-")
    listed = c.get(f"{V1}/runs").json()
    assert sorted(x["id"] for x in listed) == sorted([legacy["v1_run_id"], v1["id"]])
    picker = c.get("/api/runs").json()
    ids = [x["id"] for x in picker]
    assert len(ids) == len(set(ids)) == 3 and all(isinstance(i, int) for i in ids)
    assert ids[0] == max(ids)  # newest first, and the newest has the largest integer
    assert {x["run_id"] for x in picker} == {legacy["v1_run_id"], v1["id"], None}


def test_both_id_forms_give_the_same_payload_and_report():
    v1, _ = _v1_run()
    lid = c.get(f"{V1}/runs").json()[0]["legacy_run_id"]
    by_int, by_id = c.get(f"/api/runs/{lid}").json(), c.get(f"/api/runs/{v1['id']}").json()
    assert by_int == by_id and by_int["run_id"] == lid and by_int["v1_run_id"] == v1["id"]
    r1, r2 = c.get(f"/api/runs/{lid}/report"), c.get(f"/api/runs/{v1['id']}/report")
    assert r1.status_code == r2.status_code == 200 and "text/html" in r1.headers["content-type"] and r1.text == r2.text
    for bad in ("abc", "999999", "run-nope"):
        r = c.get(f"/api/runs/{bad}")
        assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")


def test_sqlite_only_rows_are_listed_and_readable(stores):
    payload = _legacy_row(stores, 900)
    picker = c.get("/api/runs").json()
    assert picker[0] == {"id": 900, "created": 1000.0, "title": "Old app | Cairo | 9 vs 4 EGP | n=20 | rules", "run_id": None}
    got = c.get("/api/runs/900").json()
    assert got["variants"] == payload["variants"] and got["run_id"] == 900 and got["v1_run_id"] is None
    assert c.get("/api/runs/900/report").status_code == 200
    with database().session() as s:
        assert allocate_legacy_id(s) > 900  # new integers never reuse an old sqlite id


def test_title_format():
    assert run_title({"product": "Grocery delivery app", "governorate": "dakahlia", "n": 100}, [10, 5, 7], "rules") == \
        "Grocery delivery app | Dakahlia | 10 vs 5 vs 7 EGP | n=100 | rules"
    assert run_title({"product": "x" * 80, "governorate": "egypt", "n": 5}, [1], "llm").startswith("x" * 50 + " | All Egypt")
