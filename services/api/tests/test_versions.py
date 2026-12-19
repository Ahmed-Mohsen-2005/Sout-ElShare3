"""Issue #78 / F05: every run stores the versions that actually produced it (behaviour, social, scenario engine,
analysis code, rubric, persona schema, prompts), the same at queue time and at import time."""
import asyncio
import os
import re

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app import schemas as S
from services.api.app.api.v1.deps import database, set_database
from services.api.app.db import Database, get, import_legacy_run
from services.api.app.main import Study, app, execute_study
from services.api.app.versions import _analytics_hash, analysis_version, consumer_prompt_version, run_versions
from services.api.tests.test_api_v1 import V1, ok, ready_study
from services.llm import FakeProvider, set_provider, track
from services.llm.registry import template_version
from services.simulation.behavior.model import MODEL_VERSION
from services.simulation.scenarios.engine import ENGINE_VERSION
from services.simulation.social.dynamics import SOCIAL_MODEL_VERSION
from services.trust.confidence import RUBRIC_VERSION

c = TestClient(app)
AGENT = re.compile(r"### agent_id: (\S+)\n(?:.*\n)*?Computed decision: (\w+)")


@pytest.fixture(autouse=True)
def db(tmp_path):
    set_database(Database(f"sqlite:///{tmp_path / 'v.sqlite'}").migrate())
    yield
    set_database(None)
    set_provider(None)


def test_rules_run_records_the_real_versions():
    sid = ready_study(n=10)
    queued = ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}), 202)
    run = ok(c.get(f"{V1}/runs/{queued['id']}"))
    v = run["versions"]
    assert v["confidence_rubric"] == RUBRIC_VERSION and v["behavioral_model"] == MODEL_VERSION
    assert v["scenario"] == ENGINE_VERSION and v["social_model"] == SOCIAL_MODEL_VERSION
    assert v["analysis_code"].startswith("analytics@") and v["persona_schema"] == "2"
    assert v["llm_provider"] is None and v["llm_model"] is None and v["prompt_template"] is None
    assert all(v[k] is not None for k in v if k not in ("llm_provider", "llm_model", "prompt_template"))


def test_queue_time_and_import_time_versions_agree():
    queued = run_versions("rules", 7, 3)
    result = asyncio.run(execute_study(Study(engine="rules", n=10, seed=7)))
    with database().session() as s:
        imported = get(s, S.SimulationRun, import_legacy_run(s, result)).versions
    a, b = queued.model_dump(), imported.model_dump()
    assert {k: v for k, v in a.items() if k != "sampling_method"} == {k: v for k, v in b.items() if k != "sampling_method"}
    later = run_versions("rules", 7, 3, sampling_meta={"method": "hiecs-microdata-weights"})
    assert later.sampling_method == "hiecs-microdata-weights"


def test_engine_reported_versions_win_and_long_values_fit():
    v = run_versions("rules", 1, 1, {"behavioral_model": "behavior-9", "scenario_engine": "scenario-engine-9",
                                     "social_model": "s" * 100})
    assert v.behavioral_model == "behavior-9" and v.scenario == "scenario-engine-9"
    assert len(v.social_model) == 80 and v.social_model.endswith("...")


def test_analysis_hash_is_stable_and_follows_the_code(tmp_path):
    assert analysis_version() == analysis_version()
    (tmp_path / "a.py").write_text("x = 1\n")
    first = _analytics_hash(str(tmp_path))
    (tmp_path / "a.py").write_text("x = 2\n")
    _analytics_hash.cache_clear()
    assert _analytics_hash(str(tmp_path)) != first and first.startswith("analytics@")


def _answer(model, user, fmt):
    return {"items": [{"agent_id": a, "stance": d, "reason": "بصراحة العرض ده مناسب لظروفي دلوقتي."}
                      for a, d in AGENT.findall(user)]}


def test_llm_run_records_the_prompt_the_provider_used(monkeypatch):
    monkeypatch.setenv("SES_ENGINE", "llm")
    monkeypatch.delenv("SES_MODEL", raising=False)
    set_provider(FakeProvider(_answer))
    with track() as t:
        result = asyncio.run(execute_study(Study(engine="llm", n=8, rounds=1, repeats=1, seed=3)))
    with database().session() as s:
        v = get(s, S.SimulationRun, import_legacy_run(s, result)).versions
    assert v.prompt_template in t.report()["prompt_versions"]
    assert v.prompt_template == consumer_prompt_version() and v.prompt_template.startswith("consumer_explanation@")
    assert v.llm_model == "claude-haiku-5-5" and v.llm_provider == "fake"
    assert v.behavioral_model == MODEL_VERSION  # numbers come from the behaviour model in both engines


def test_template_version_matches_provider_parse():
    from pydantic import BaseModel

    class Out(BaseModel):
        x: int
    fake = FakeProvider(lambda m, u, f: {"x": 1})
    with track() as t:
        asyncio.run(fake.parse(role="consumer", user="hi", output_format=Out, system="sys", prompt_id="p", template="T:"))
    assert t.report()["prompt_versions"] == [template_version("p", "sys", "T:", Out)]
