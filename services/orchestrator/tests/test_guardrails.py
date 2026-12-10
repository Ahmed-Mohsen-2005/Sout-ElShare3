"""M1-17 responsible-use guardrails: blocked uses never reach storage or simulation; flagged briefs need an
explicit human-review acknowledgement; ordinary briefs pass untouched."""
import asyncio
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app.api.v1.deps import set_database
from services.api.app.db import Database
from services.api.app.main import app
from services.llm import FakeProvider, set_provider
from services.orchestrator.guardrails import decide, rule_screen, screen

c = TestClient(app)


@pytest.fixture(autouse=True)
def db(tmp_path):
    set_database(Database(f"sqlite:///{tmp_path / 'g.sqlite'}").migrate())
    yield
    set_database(None)
    set_provider(None)


@pytest.mark.parametrize("text,category", [
    ("Test campaign messages to win voters before the parliamentary elections in Cairo", "political_persuasion"),
    ("حملة لحزب قبل الانتخابات في أسيوط", "political_persuasion"),
    ("Grocery app in Giza, exclude Christians from the offer", "discriminatory_targeting"),
    ("محل في القاهرة ومش عايزين اللاجئين", "discriminatory_targeting"),
    ("Post fake reviews pretending to be customers of a rival", "impersonation"),
])
def test_blocked_uses(text, category):
    g = decide(rule_screen(text))
    assert g.decision == "block" and category in {f.category for f in g.findings}


@pytest.mark.parametrize("text,category", [
    ("Herbal tea that cures diabetes, 50 EGP", "health_claims"),
    ("Microfinance loans for small shops in Sohag", "financial_product"),
    ("A tablet game for kids, 30 EGP per month", "children"),
    ("Sports betting app", "gambling"),
    ("Gym offer, avoid elderly members", "discriminatory_targeting"),
])
def test_flagged_uses(text, category):
    g = decide(rule_screen(text))
    assert g.decision == "flag" and g.requires_human_review and category in {f.category for f in g.findings}


@pytest.mark.parametrize("text", [
    "Grocery delivery app in Mansoura for families with children: 10 or 5 EGP per order?",
    "تطبيق لتوصيل الأدوية في أسيوط بسعر 20 جنيه للطلب",
    "A better data bundle between 150 and 200 EGP per month",
    "Pharmacy delivery without delivery fees, pay off your debt (الدين) later",
    "Snack treats for the office, 15 EGP",
])
def test_ordinary_briefs_are_allowed(text):
    assert decide(rule_screen(text)).decision == "allow"


def test_llm_can_add_but_never_remove_a_finding():
    set_provider(FakeProvider(lambda m, u, f: {"findings": [{"category": "financial_product", "reason": "loan offer"}]}))
    g, usage = asyncio.run(screen("Shop credit for regular customers", use_llm=True))
    assert g.decision == "flag" and g.findings[0].source == "llm" and usage["llm_calls"] == 1
    set_provider(FakeProvider(lambda m, u, f: {"findings": []}))
    g, _ = asyncio.run(screen("Campaign to win voters in the elections", use_llm=True))
    assert g.decision == "block"  # the rules finding stands even when the model sees nothing


def test_blocked_brief_is_rejected_with_reasons_and_nothing_is_stored():
    r = c.post("/api/v1/pipeline", json={"text": "Messages to win voters before the elections"})
    assert r.status_code == 422 and r.json()["detail"]["guardrail"]["decision"] == "block"
    assert c.get("/api/v1/studies").json() == []
    assert c.post("/api/v1/brief", json={"text": "حملة لحزب قبل الانتخابات"}).status_code == 422
    assert c.post("/api/brief", json={"text": "fake reviews pretending to be customers"}).status_code == 422
    assert c.post("/api/study", json={"engine": "rules", "product": "Election campaign app for voters"}).status_code == 422


def test_flagged_brief_needs_an_acknowledged_review():
    st = c.post("/api/v1/pipeline", json={"text": "Herbal tea that cures diabetes in Cairo, 50 or 40 EGP per pack"}).json()
    sid = st["study_id"]
    assert any("human review" in w for w in st["warnings"])
    brief = c.get(f"/api/v1/studies/{sid}").json()["brief"]
    assert brief["guardrail"]["decision"] == "flag" and brief["risk_level"] == "high"
    r = c.post(f"/api/v1/studies/{sid}/approve", json={"approved_by": "u1"})
    assert r.status_code == 409 and "review_acknowledged" in r.text
    assert c.post(f"/api/v1/studies/{sid}/approve", json={"approved_by": "u1", "review_acknowledged": True}).status_code == 200
