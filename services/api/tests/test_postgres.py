"""PostgreSQL checks (task M1-18). Skipped unless SES_TEST_DATABASE_URL points at a disposable PostgreSQL database:
    SES_TEST_DATABASE_URL=postgresql+psycopg://ses:ses@localhost:5432/ses python -m pytest -q services/api/tests/test_postgres.py
The database is reset (downgraded to base and migrated) by these tests."""
import json
import os

import pytest

URL = os.environ.get("SES_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL.startswith("postgresql"), reason="SES_TEST_DATABASE_URL not set to PostgreSQL")

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

from alembic.autogenerate import compare_metadata  # noqa: E402
from alembic.migration import MigrationContext  # noqa: E402

from services.api.app import schemas as S  # noqa: E402
from services.api.app.api.v1.deps import set_database  # noqa: E402
from services.api.app.db import Database, import_legacy_run, list_, migrate  # noqa: E402
from services.api.app.db.models import Base  # noqa: E402


@pytest.fixture(scope="module")
def db():
    migrate(URL, "base")
    d = Database(URL).migrate()
    set_database(d)
    yield d
    set_database(None)
    migrate(URL, "base")


def test_migrations_match_the_models(db):
    with db.engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []


def test_cached_demo_run_imports(db):
    demo = json.load(open("services/api/demo_run.json", encoding="utf-8"))
    with db.session() as s:
        rid = import_legacy_run(s, demo)
    with db.session() as s:
        assert len(list_(s, S.AgentReaction, run_id=rid)) == sum(len(v["rounds"]) * len(demo["personas"]) for v in demo["variants"])


def test_v1_flow(db):
    from services.api.tests import test_api_v1 as T
    T.test_full_flow_from_study_to_report()
    T.test_run_is_reproducible_with_the_same_seed()
    T.test_trust_overview_reports_the_measured_benchmark()


def test_orchestrator_pipeline(db):
    from services.orchestrator.tests import test_pipeline as P
    P.test_pipeline_stops_at_approval_then_runs_to_a_report()
