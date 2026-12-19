"""M1-03 database layer: migrations match the models, schema objects round-trip, and a stored run can be
reloaded and replayed from its stored request, versions and seed."""
import os
from datetime import datetime, timezone

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from pydantic import ValidationError
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from services.api.app import schemas as S
from services.api.app.db import Database, dataset_version, get, import_legacy_run, list_, replay_request, save, version_drift
from services.api.app.db.models import Base
from services.api.app.main import app
from services.simulation.behavior.model import MODEL_VERSION

NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)
client = TestClient(app)


@pytest.fixture()
def db(tmp_path):
    return Database(f"sqlite:///{tmp_path / 'ses.sqlite'}").migrate()


def test_migrations_create_exactly_the_model_tables(db):
    with db.engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], f"models and migrations differ; add a migration: {diff}"
    assert set(inspect(db.engine).get_table_names()) >= {"simulation_runs", "agent_reactions", "personas", "run_events"}


def test_schema_objects_round_trip(db):
    study = S.Study(id="st1", title="Delivery fee", business_problem="Which fee?", objective="choose a fee",
                    design=S.StudyDesign(research_questions=["q"], hypotheses=[S.Hypothesis(text="h")],
                                         proposed_sample_size=50, sample_size_rationale="demo", approved_at=NOW),
                    created_at=NOW, updated_at=NOW)
    event = S.AuditEvent(id="ev1", organization_id="o", user_id="u", action="study.approve", resource_type="study",
                         resource_id="st1", timestamp=NOW, metadata={"by": "u"})
    with db.session() as s:
        save(s, study)
        save(s, event)
    with db.session() as s:
        back = get(s, S.Study, "st1")
        assert back.design.hypotheses[0].label == "proposed hypothesis"
        assert back.design.approved_at.replace(tzinfo=timezone.utc) == NOW
        assert get(s, S.AuditEvent, "ev1").metadata == {"by": "u"}
        assert get(s, S.Study, "missing") is None


def test_rows_are_validated_on_the_way_in(db):
    bad = S.Measures.model_construct(interest_pct=None)  # bypasses validation, as a buggy caller might
    with pytest.raises(ValidationError):
        with db.session() as s:
            save(s, S.ScenarioResult.model_construct(scenario_id="x", n=1, measures=bad, confidence=None), run_id="r")


def _study(body):
    r = client.post("/api/study", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_legacy_run_is_stored_with_versions_and_provenance(db):
    result = _study({"engine": "rules", "n": 30, "scenarios": [{"name": "10 EGP", "price": 10}, {"name": "5 EGP", "price": 5}]})
    with db.session() as s:
        rid = import_legacy_run(s, result)
    with db.session() as s:
        run = get(s, S.SimulationRun, rid)
        assert run.status == "completed" and run.seed == 7 and run.sample_size == 30 and run.rounds == 3
        assert run.versions.dataset == dataset_version() and run.versions.behavioral_model == MODEL_VERSION
        assert len(run.scenario_ids) == 2
        assert len(list_(s, S.Persona, run_id=rid)) == 30
        reactions = list_(s, S.AgentReaction, run_id=rid, scenario_id=run.scenario_ids[0])
        assert len(reactions) == 30 * 4  # round 0 + 3 word-of-mouth rounds
        r0 = next(r for r in reactions if r.round_number == 0)
        assert r0.structured_response.interest_score is None  # not modelled by this engine: not back-filled
        assert r0.structured_response.willingness_to_pay.calibration_status == "uncalibrated"
        measures = {m.metric_name: m for m in list_(s, S.AnalysisResult, run_id=rid, scenario_id=run.scenario_ids[0],
                                                    segment_key="all")}
        assert measures["actual_purchases"].metric_value is None and measures["actual_purchases"].status == "missing"
        assert measures["modelled_conversion_pct"].status == "assumption"
        assert measures["stated_intent_pct"].uncertainty is not None
        sr = get(s, S.ScenarioResult, rid, run.scenario_ids[1])
        assert sr.confidence.label in ("moderate", "low")
        assert get(s, S.Scenario, run.scenario_ids[1]).changed_variables == {"price": 5}
        edges = list_(s, S.SocialEdge, run_id=rid)
        assert edges and all(e.status == "assumption" for e in edges)
        changed = [o for o in list_(s, S.OpinionState, run_id=rid) if o.changed]
        assert all(o.change_reason for o in changed)


def test_stored_run_replays_to_the_same_result(db):
    result = _study({"engine": "rules", "n": 25, "seed": 11})
    with db.session() as s:
        rid = import_legacy_run(s, result)
        body = replay_request(s, rid)
        assert version_drift(s, rid, {**result["versions"], "dataset": dataset_version()}) == {}
        assert version_drift(s, rid, {"behavioral_model": "behavior-next"}) == {"behavioral_model": (MODEL_VERSION, "behavior-next")}
    again = _study(body)
    for a, b in zip(result["variants"], again["variants"]):
        assert a["summary"]["measures"] == b["summary"]["measures"]
        assert a["rounds"] == b["rounds"]


def test_stored_strings_fit_their_columns(db):
    """SQLite ignores VARCHAR lengths; PostgreSQL does not. Check every stored value fits (composite ids are long)."""
    from sqlalchemy import String, func, select
    result = _study({"engine": "rules", "n": 30, "governorate": "egypt"})  # national run: long governorate segments
    with db.session() as s:
        import_legacy_run(s, result)
        for table in Base.metadata.sorted_tables:
            for col in table.columns:
                if isinstance(col.type, String) and col.type.length:
                    longest = s.scalar(select(func.max(func.length(col))))
                    assert (longest or 0) <= col.type.length, f"{table.name}.{col.name}: {longest} > {col.type.length}"


def test_migrate_to_base_really_downgrades(tmp_path):
    """migrate(url, "base") once silently did nothing (it called upgrade); it must drop the tables."""
    from services.api.app.db import migrate
    url = f"sqlite:///{tmp_path / 'down.sqlite'}"
    d = Database(url).migrate()
    assert "simulation_runs" in inspect(d.engine).get_table_names()
    migrate(url, "base")
    assert set(inspect(Database(url).engine).get_table_names()) <= {"alembic_version"}
