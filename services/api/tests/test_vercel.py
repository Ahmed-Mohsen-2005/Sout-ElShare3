"""M1-18 hosting on Vercel: inline runs, reports from the stored result on any instance, hosted database URLs,
writable defaults, and a vercel.json whose entrypoint and routes match the app."""
import importlib
import json
import os
from pathlib import Path

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app.api.v1.deps import set_database
from services.api.app.db import Database
from services.api.app.db import models as M
from services.api.app.db.session import ROOT as DB_ROOT, database_url, normalize_url
from services.api.app.main import app
from services.api.tests.test_api_v1 import V1, ok, ready_study

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture()
def db(tmp_path):
    d = Database(f"sqlite:///{tmp_path / 'v.sqlite'}").migrate()
    set_database(d)
    yield d
    set_database(None)


def test_inline_mode_returns_the_finished_run(db, monkeypatch):
    monkeypatch.setenv("SES_RUN_MODE", "inline")
    sid = ready_study(n=20)
    run = ok(TestClient(app).post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}), 202)
    assert run["status"] == "completed" and run["completed_at"]


def test_vercel_defaults_to_inline(monkeypatch):
    from services.api.app.api.v1.runs import inline_runs
    monkeypatch.delenv("SES_RUN_MODE", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    assert not inline_runs()
    monkeypatch.setenv("VERCEL", "1")
    assert inline_runs()
    monkeypatch.setenv("SES_RUN_MODE", "background")
    assert not inline_runs()


def test_report_is_built_from_the_stored_result_when_the_legacy_store_is_gone(db):
    c = TestClient(app)
    sid = ready_study(n=20)
    rid = ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}), 202)["id"]
    with db.session() as s:
        row = s.get(M.SimulationRun, rid)
        assert row.payload and row.payload["variants"]
        row.legacy_run_id = 999999  # as on another serverless instance: the local legacy store has no such row
    rep = ok(c.post(f"{V1}/runs/{rid}/reports"), 201)
    assert len(rep["sections"]) == 15


@pytest.mark.parametrize("given,expected", [
    ("postgres://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
    ("postgresql://u:p@h/db?sslmode=require", "postgresql+psycopg://u:p@h/db?sslmode=require"),
    ("postgresql+psycopg://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
    ("sqlite:////tmp/x.sqlite", "sqlite:////tmp/x.sqlite"),
])
def test_hosted_database_urls(given, expected):
    assert normalize_url(given) == expected


def test_database_url_sources(monkeypatch):
    for k in ("SES_DATABASE_URL", "DATABASE_URL", "POSTGRES_URL", "VERCEL"):
        monkeypatch.delenv(k, raising=False)
    url = database_url()  # compare paths, not strings: Windows renders ROOT with backslashes
    assert url.startswith("sqlite:///")
    local = Path(url.removeprefix("sqlite:///"))
    assert local == DB_ROOT / "ses.sqlite"
    if "/tmp/" not in DB_ROOT.as_posix():  # a checkout under /tmp (some CI workspaces) is still local
        assert "/tmp/" not in local.as_posix()
    monkeypatch.setenv("VERCEL", "1")
    assert database_url() == "sqlite:////tmp/ses.sqlite"  # read-only code directory on Vercel
    monkeypatch.setenv("POSTGRES_URL", "postgres://u:p@neon/db")
    assert database_url() == "postgresql+psycopg://u:p@neon/db"
    monkeypatch.setenv("SES_DATABASE_URL", "postgresql://a:b@c/d")
    assert database_url() == "postgresql+psycopg://a:b@c/d"  # explicit setting wins


def test_vercel_json_matches_the_app():
    cfg = json.loads((ROOT / "vercel.json").read_text())
    api = cfg["services"]["api"]
    module, attr = api["entrypoint"].split(":")
    assert getattr(importlib.import_module(module), attr) is app
    fn = next(iter(api["functions"]))
    assert (ROOT / fn).exists() and api["functions"][fn]["maxDuration"] <= 300  # Hobby maximum
    assert (ROOT / cfg["services"]["web"]["root"] / "package.json").exists()
    assert cfg["rewrites"][0] == {"source": "/api/(.*)", "destination": {"service": "api"}}
    assert cfg["rewrites"][-1]["destination"] == {"service": "web"}  # catch-all last
    paths = app.openapi()["paths"]
    assert "/api/v1/studies" in paths and "/api/meta" in paths


def test_pipeline_resume_runs_inline_too(db, monkeypatch):
    monkeypatch.setenv("SES_RUN_MODE", "inline")
    c = TestClient(app)
    sid = c.post(f"{V1}/pipeline", json={"text": "Grocery delivery app in Mansoura: 10 or 5 EGP per order?"}).json()["study_id"]
    c.post(f"{V1}/studies/{sid}/approve")
    st = ok(c.post(f"{V1}/pipeline/{sid}/resume", json={"engine": "rules"}), 202)
    assert st["status"] == "completed" and st["report_id"]
