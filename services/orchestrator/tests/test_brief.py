"""M1-08 Brief Agent v2: language detection, deterministic gap/contradiction checks, LLM path, rules fallback."""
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
from services.orchestrator.brief import check, detect_language, extract_brief, rules_extract

c = TestClient(app)
LLM_OUT = {"study_name": "Pharmacy delivery Asyut", "business_problem": "Which delivery fee for a pharmacy app in Asyut?",
           "product_service": "Pharmacy delivery app", "category": "health", "current_proposition": None,
           "target_market": None, "target_audience": "families", "geographic_scope": "asyut",
           "primary_decision": "delivery fee", "alternatives": ["20 EGP", "10 EGP"], "competitors": ["local pharmacy"],
           "price_min": 10, "price_max": 20, "price_unit": "per_purchase", "success_metric": None, "constraints": [],
           "evidence_required": None, "risk_level": "high", "missing_information": ["success metric"], "contradictions": []}


@pytest.fixture(autouse=True)
def db(tmp_path):
    set_database(Database(f"sqlite:///{tmp_path / 'b.sqlite'}").migrate())
    yield
    set_database(None)
    set_provider(None)


@pytest.mark.parametrize("text,lang", [
    ("تطبيق توصيل أدوية في أسيوط", "ar"),
    ("A grocery delivery app in Mansoura", "en"),
    ("3ayez a3mel app tawseel fel Mansoura", "franco"),
    ("app توصيل في المنصورة", "mixed"),
])
def test_language_detection(text, lang):
    assert detect_language(text) == lang


def test_rules_extract_and_gaps():
    b = rules_extract("تطبيق لتوصيل الأدوية في أسيوط بسعر 20 جنيه للطلب أو 10 جنيه")
    assert b.parsed_by == "regex" and b.category == "health" and b.geographic_scope == "asyut"
    assert b.price_range.min == 10 and b.price_range.max == 20 and b.alternatives == ["20 EGP", "10 EGP"]
    assert b.product_service == "تطبيق لتوصيل الأدوية" and b.current_proposition == "20 EGP"
    assert b.missing_information == []  # product, decision and alternatives all present
    vague = rules_extract("فكرة مشروع جديد")
    assert "at least one price or alternative to test" in vague.missing_information
    assert any("decision" in m for m in vague.missing_information)


def test_contradictions_are_found_by_rules():
    b = S.StudyBrief(study_name="x", business_problem="x", product_service="x", category="food", primary_decision="price",
                     price_range=S.PriceRange(min=20, max=10), geographic_scope="atlantis")
    missing, contradictions = check(b)
    assert missing == [] and len(contradictions) == 2


def test_llm_path_merges_model_gaps_with_rule_gaps():
    set_provider(FakeProvider(lambda m, u, f: LLM_OUT))
    b, usage = asyncio.run(extract_brief("Pharmacy delivery in Asyut, 20 or 10 EGP per order", use_llm=True))
    assert b.parsed_by == "llm" and b.risk_level == "high" and b.price_range.max == 20
    assert b.missing_information == ["success metric"] and usage["prompt_versions"][0].startswith("brief_v2@")


def test_llm_cannot_skip_a_critical_gap():
    set_provider(FakeProvider(lambda m, u, f: {**LLM_OUT, "primary_decision": "", "missing_information": []}))
    b, _ = asyncio.run(extract_brief("Pharmacy delivery in Asyut", use_llm=True))
    assert any("decision" in m for m in b.missing_information)


def test_llm_failure_falls_back_to_rules():
    set_provider(FakeProvider(lambda m, u, f: RuntimeError("overloaded")))
    b, usage = asyncio.run(extract_brief("Grocery app in Cairo, 30 or 15 EGP", use_llm=True))
    assert b.parsed_by == "regex" and usage["fallback"] == "RuntimeError" and usage["llm_fallbacks"] == 1


def test_brief_endpoints_store_and_gate_approval():
    r = c.post("/api/v1/brief", json={"text": "Grocery app in Cairo, 30 or 15 EGP per order"}).json()
    assert r["brief"]["geographic_scope"] == "cairo" and r["llm_usage"] is None
    sid = c.post("/api/v1/studies", json={"title": "t", "business_problem": "b", "objective": "o"}).json()["id"]
    c.post(f"/api/v1/studies/{sid}/design", json={"research_questions": [], "hypotheses": [], "proposed_sample_size": 50,
                                                 "sample_size_rationale": "x"})
    stored = c.post(f"/api/v1/studies/{sid}/brief", json={"text": "فكرة مشروع جديد"}).json()["brief"]
    assert stored["missing_information"]
    assert c.get(f"/api/v1/studies/{sid}").json()["brief"]["missing_information"] == stored["missing_information"]
    assert c.post(f"/api/v1/studies/{sid}/approve").status_code == 409  # gaps block approval


def test_legacy_brief_endpoint_current_price_and_short_product():
    from fastapi.testclient import TestClient
    from services.api.app.main import app
    p = TestClient(app).post("/api/brief", json={"text": "Grocery delivery app in Mansoura. We charge 5 EGP per order "
                                                         "instead of 10 EGP; should we go back?"}).json()
    assert p["price_a"] == 10 and p["price_b"] == 5 and p["product"] == "Grocery delivery app"
    assert p["channel"] == "online" and p["governorate"] == "dakahlia"
