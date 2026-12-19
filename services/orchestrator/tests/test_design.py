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
    assert [x.offer.price for x in scen] == [10.0, 5.0] and usage is None  # stated order: 10 first, never sorted
    assert [x.name for x in scen] == ["Baseline: 10 EGP", "Lower price: 5 EGP"]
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


DEMO = ("Grocery delivery app in Mansoura. Our delivery fee today is 10 EGP per order; should we cut it to 5 EGP, "
        "or keep 10 EGP with a 30% off first-order promo, or add phone ordering?")


def test_rules_designer_on_the_demo_brief():
    """Issue #83: baseline = current price, then lower price, promo and channel; 30% is never a 30 EGP price."""
    from services.orchestrator.brief import rules_extract
    design, scen, plan, warnings, _ = asyncio.run(propose(rules_extract(DEMO), engine="rules", rounds=3, max_n=1000,
                                                          use_llm=False))
    assert [x.name for x in scen] == ["Baseline: 10 EGP", "Lower price: 5 EGP", "Promo: 30% off", "Channel: phone ordering"]
    assert [(x.offer.price, x.offer.discount_pct, x.offer.channel) for x in scen] == [
        (10, 0, "online"), (5, 0, "online"), (10, 30, "online"), (10, 0, "delivery")]
    assert scen[2].offer.list_price == 10 and scen[2].offer.message == "keep 10 EGP with a 30% off first-order promo"
    assert "baseline: Baseline: 10 EGP" in plan[1]
    hyps = [h.text for h in design.hypotheses]
    assert "A lower price than the baseline raises stated intent among the selected audience" in hyps
    others = [x.name for x in scen[1:]]
    for h in hyps:  # never two non-baseline scenarios in one hypothesis
        assert sum(n in h for n in others) <= 1
    assert all(h.label == "proposed hypothesis" for h in design.hypotheses)
    assert "Grocery delivery app" in design.research_questions[0] and "Mansoura." not in design.research_questions[0]
    assert not any("shortened" in w for w in warnings)


def test_llm_duplicate_names_are_made_unique():
    draft = {"research_questions": ["q"], "hypotheses": [], "complexity": "low",
             "scenarios": [{"name": "10 EGP", "price": 10}, {"name": "10 EGP", "price": 10, "discount_pct": 20},
                           {"name": "10 egp", "price": 5}]}
    set_provider(FakeProvider(lambda m, u, f: draft))
    _, scen, *_ = asyncio.run(propose(BRIEF, engine="llm", rounds=3, max_n=1000, use_llm=True))
    assert [x.name for x in scen] == ["10 EGP", "10 EGP (2)", "10 egp (3)"]


def test_shortened_product_name_is_flagged_not_blocking():
    from services.orchestrator.brief import rules_extract
    b = rules_extract("I am thinking about whether people would pay 10 or 15 EGP for the thing we make at home")
    assert b.product_service.endswith("...") and b.missing_information == []
    *_, warnings, _ = asyncio.run(propose(b, engine="rules", rounds=3, max_n=1000, use_llm=False))
    assert "Product name was shortened automatically: check it before approving" in warnings
    long = BRIEF.model_copy(update={"product_service": "x" * 61})
    assert any("shortened" in w for w in asyncio.run(propose(long, engine="rules", rounds=3, max_n=1000, use_llm=False))[3])


def test_pipeline_on_rules_proposes_the_demo_scenarios():
    sid = c.post("/api/v1/pipeline", json={"text": DEMO}).json()["study_id"]
    names = [x["name"] for x in c.get(f"/api/v1/studies/{sid}/scenarios").json()]
    assert names == ["Baseline: 10 EGP", "Lower price: 5 EGP", "Promo: 30% off", "Channel: phone ordering"]
    assert c.get(f"/api/v1/studies/{sid}").json()["brief"]["product_service"] == "Grocery delivery app"
