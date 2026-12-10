"""M1-22 operations: request ids, no leaked internals on errors, health/readiness, environment checks,
backup and restore round trip."""
import json
import logging
import os
import shutil
import subprocess

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app import ops
from services.api.app.api.v1.deps import set_database
from services.api.app.db import Database, list_
from services.api.app.db.backup import backup, restore
from services.api.app.main import app
from services.api.app import schemas as S


@pytest.fixture()
def db(tmp_path):
    d = Database(f"sqlite:///{tmp_path / 'ops.sqlite'}").migrate()
    set_database(d)
    yield d
    set_database(None)


def test_request_id_is_returned_and_echoed(db):
    c = TestClient(app)
    assert len(c.get("/api/meta").headers["x-request-id"]) == 16
    assert c.get("/api/meta", headers={"X-Request-ID": "abc123"}).headers["x-request-id"] == "abc123"


def test_unhandled_errors_do_not_leak_internals(db, monkeypatch):
    def boom():
        raise RuntimeError("secret connection string postgres://user:pw@host")
    monkeypatch.setattr("services.api.app.api.v1.population.coverage", boom)
    r = TestClient(app, raise_server_exceptions=False).get("/api/v1/population/coverage")
    assert r.status_code == 500 and r.json()["detail"] == "Internal error" and r.json()["request_id"]
    assert "secret" not in r.text and "postgres" not in r.text


def test_health_and_readiness(db):
    c = TestClient(app)
    assert c.get("/healthz").json() == {"status": "ok"}
    r = c.get("/readyz").json()
    assert r["status"] == "ok" and r["schema"] == r["head"]


def test_json_logs(capsys):
    rec = logging.LogRecord("ses", logging.INFO, __file__, 1, "request", None, None)
    rec.fields = {"request_id": "r1", "status": 200}
    out = json.loads(ops.JsonFormatter().format(rec))
    assert out["message"] == "request" and out["request_id"] == "r1" and out["status"] == 200


def test_production_refuses_unsafe_settings(monkeypatch):
    monkeypatch.setenv("SES_ENV", "production")
    for k in ("SES_AUTH", "SES_CORS_ORIGINS", "SES_DATABASE_URL", "SES_RATE_LIMIT_PER_MIN"):
        monkeypatch.delenv(k, raising=False)
    assert len(ops.config_problems()) == 4
    with pytest.raises(RuntimeError, match="Unsafe settings"):
        ops.check_config()
    monkeypatch.setenv("SES_AUTH", "on")
    monkeypatch.setenv("SES_CORS_ORIGINS", "https://demo.example.org")
    monkeypatch.setenv("SES_DATABASE_URL", "postgresql+psycopg://u:p@db/ses")
    monkeypatch.setenv("SES_RATE_LIMIT_PER_MIN", "30")
    assert ops.config_problems() == []
    monkeypatch.setenv("SES_ENV", "local")
    monkeypatch.delenv("SES_AUTH")
    assert ops.config_problems() == []  # laptops are not restricted


def test_sqlite_backup_restore_round_trip(db, tmp_path):
    c = TestClient(app)
    sid = c.post("/api/v1/studies", json={"title": "keep me", "business_problem": "b", "objective": "o"}).json()["id"]
    path = backup(str(tmp_path / "backup.sqlite"), db.url)
    c.delete(f"/api/v1/studies/{sid}")
    with db.session() as s:
        assert list_(s, S.Study) == []
    restore(path, db.url)
    with db.session() as s:
        assert [x.title for x in list_(s, S.Study)] == ["keep me"]


@pytest.mark.skipif(not (os.environ.get("SES_TEST_DATABASE_URL", "").startswith("postgresql") and shutil.which("pg_dump")),
                    reason="needs SES_TEST_DATABASE_URL and pg_dump")
def test_postgres_backup_restore_round_trip(tmp_path):
    url = os.environ["SES_TEST_DATABASE_URL"]
    from services.api.app.db.backup import pg_versions
    client, server = pg_versions(url)
    if client != server:
        pytest.skip(f"pg_dump {client} does not match server {server}")
    from services.api.app.db import migrate
    migrate(url, "base")
    d = Database(url).migrate()
    set_database(d)
    try:
        c = TestClient(app)
        c.post("/api/v1/studies", json={"title": "pg keep", "business_problem": "b", "objective": "o"})
        path = backup(str(tmp_path / "pg.dump"), url)
        migrate(url, "base")
        restore(path, url)
        with d.session() as s:
            assert [x.title for x in list_(s, S.Study)] == ["pg keep"]
    finally:
        set_database(None)
        migrate(url, "base")
