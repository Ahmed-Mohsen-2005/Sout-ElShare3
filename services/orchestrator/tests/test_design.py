"""M1-09 Study Designer: numbers from formulas, prices only from the brief, proposals never auto-approved."""
import asyncio
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app import schemas as S
from services.api.app.api.v1.deps import set_database
from services.api.app.db import Database
from services.api.app.main import app
from services.llm import FakeProvider, set_provider
from services.llm.registry import cost_usd
from services.orchestrator.design import cost_estimate, propose, sample_size

c = TestClient(app)
BRIEF = S.StudyBrief(study_name="Delivery fee", business_problem="Grocery delivery in Mansoura: 10 or 5 EGP per order?",
                     product_service="Grocery delivery app", category="food", geographic_scope="dakahlia",
                     primary_decision="delivery fee", alternatives=["10 EGP", "5 EGP"],
                     price_range=S.PriceRange(min=5, max=10), target_audience="families")


@pytest.fixture(autouse=True)
def db(tmp_path):
    set_database(Database(f"sqlite:///{tmp_path / 'd.sqlite'}").migrate())
    yield
    set_database(None)
    set_provider(None)


def test_sample_size_follows_the_rubric():
    n, why = sample_size(1000)
    assert n == 100 and "97" in why and "not accuracy" in why  # ceil(1.96^2 * 0.25 / 0.1^2) = 97, rubric min 100
    assert sample_size(60)[0] == 60 and "Capped" in sample_size(60)[1]


def test_cost_estimate_never_guesses_tokens():
    assert cost_estimate(100, 3, 2, "rules", 3, None).llm_calls == 0
    est = cost_estimate(100, 3, 2, "llm", 1, None)
    assert est.llm_calls == 800 and est.cost_usd is None and "unknown" in est.method
    measured = cost_estimate(100, 3, 2, "llm", 1, (400, 400_000, 40_000))  # 1,000 in / 100 out per call
    assert measured.cost_usd == pytest.approx(round(cost_usd("claude-haiku-5-5", 800_000, 80_000), 4))


def test_rules_proposal_uses_only_stated_prices():
    design, scen, plan, warnings, usage = asyncio.run(propose(BRIEF, engine="rules", rounds=3, max_n=1000, use_llm=False))
    assert [x.offer.price for x in scen] == [5.0, 10.0] and usage is None
    assert all(h.label == "proposed hypothesis" for h in design.hypotheses)
    assert design.approved_at is None and design.proposed_sample_size == 100
    assert any("Nothing runs until you approve" in p for p in plan)


def test_llm_scenario_with_an_invented_price_is_dropped():
    draft = {"research_questions": ["q"], "hypotheses": ["A lower fee raises intent"], "complexity": "low",
             "scenarios": [{"name": "10 EGP", "price": 10}, {"name": "7 EGP", "price": 7},
                           {"name": "Promo", "price": 10, "discount_pct": 30, "message": "first month 30% off"}]}
    set_provider(FakeProvider(lambda m, u, f: draft))
    design, scen, plan, warnings, usage = asyncio.run(propose(BRIEF, engine="llm", rounds=3, max_n=1000, use_llm=True))
    assert [x.name for x in scen] == ["10 EGP", "Promo"]
    assert scen[1].offer.list_price == 10 and scen[1].offer.discount_pct == 30
    assert any("7 EGP" in w and "not stated" in w for w in warnings)
    assert usage["prompt_versions"][0].startswith("study_design_v1@")


def test_propose_endpoint_needs_a_brief_and_saves_nothing():
    sid = c.post("/api/v1/studies", json={"title": "t", "business_problem": "b", "objective": "o"}).json()["id"]
    assert c.post(f"/api/v1/studies/{sid}/design/propose").status_code == 409
    c.patch(f"/api/v1/studies/{sid}", json={"brief": BRIEF.model_dump(mode="json")})
    p = c.post(f"/api/v1/studies/{sid}/design/propose").json()
    assert len(p["proposed_scenarios"]) == 2 and p["design"]["cost_estimate"]["llm_calls"] == 0
    assert c.get(f"/api/v1/studies/{sid}/design").status_code == 404  # proposal is not saved
    assert c.get(f"/api/v1/studies/{sid}/scenarios").json() == []
