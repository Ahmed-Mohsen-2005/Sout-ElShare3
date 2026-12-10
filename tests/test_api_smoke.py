"""End-to-end smoke tests on the rules engine (no API key needed). Run: pytest -q  (from the repo root)."""
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app.main import app

c = TestClient(app)


def test_meta_lists_all_governorates_and_categories():
    m = c.get("/api/meta").json()
    assert len(m["governorates"]) == 28  # 27 + all Egypt
    assert {x["key"] for x in m["categories"]} >= {"food", "restaurants", "education", "health"}


CASES = [
    dict(),
    dict(product="Food delivery app", category="restaurants", governorate="cairo", price_a=30, price_b=15, purchases_per_month=6),
    dict(product="English course", category="education", governorate="sohag", price_a=800, price_b=500, unit="per_month", channel="store", n=80),
    dict(product="Data bundle", category="communication", governorate="egypt", price_a=200, price_b=150, unit="per_month", channel="any", n=200, reference_price=180),
    dict(product="Washing machine", category="furnishings", governorate="new_valley", price_a=18000, price_b=14000, unit="one_time", channel="store", n=20, area="urban"),
]


@pytest.mark.parametrize("case", CASES)
def test_study_runs_for_any_offer_and_governorate(case):
    r = c.post("/api/study", json={**case, "engine": "rules"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert len(j["personas"]) == case.get("n", 50)
    assert j["run_data"], "every run must report the data it used"
    for p in j["personas"]:
        assert all(f["status"] in ("published", "derived", "assumption") for f in p["facts"])
    for v in j["variants"]:
        assert len(v["rounds"]) == 4  # round 0 + 3 word-of-mouth rounds (blueprint 21)
        m = v["summary"]["measures"]
        assert set(m) == {"interest_pct", "stated_intent_pct", "modelled_conversion_pct", "actual_purchases"}
        assert m["modelled_conversion_pct"]["status"] == "assumption" and m["actual_purchases"]["value"] is None
        assert v["summary"]["confidence"]["label"] in ("moderate", "low")


def test_same_seed_is_reproducible():
    a = c.post("/api/study", json={"engine": "rules", "n": 30}).json()
    b = c.post("/api/study", json={"engine": "rules", "n": 30}).json()
    assert a["variants"][0]["summary"]["final"] == b["variants"][0]["summary"]["final"]


def test_bad_inputs_are_rejected():
    assert c.post("/api/study", json={"governorate": "atlantis"}).status_code == 400
    assert c.post("/api/study", json={"n": 5000}).status_code == 400


def test_brief_parser_regex_fallback():
    p = c.post("/api/brief", json={"text": "تطبيق لتوصيل الأدوية في أسيوط بسعر 20 جنيه للطلب أو 10 جنيه"}).json()
    assert p["governorate"] == "asyut" and p["category"] == "health" and p["price_a"] == 20


def test_n_scenarios_share_one_population_and_record_changes():
    body = {"engine": "rules", "n": 60, "scenarios": [
        {"name": "Baseline 10 EGP", "price": 10},
        {"name": "Promo 20% off", "price": 10, "discount_pct": 20},
        {"name": "5 EGP", "price": 5},
        {"name": "WhatsApp ordering", "price": 10, "channel": "delivery"},
    ]}
    j = c.post("/api/study", json=body).json()
    assert len(j["variants"]) == 4
    assert j["variants"][0]["brief"]["changed_variables"] == {}
    assert j["variants"][1]["brief"]["price"] == 8 and "discount_pct" in j["variants"][1]["brief"]["changed_variables"]
    assert j["variants"][3]["brief"]["changed_variables"] == {"channel": "delivery"}
    assert all(v["summary"]["stability"]["runs"] == 3 for v in j["variants"])
    lo, hi = j["variants"][0]["summary"]["interested_ci"]
    assert lo <= j["variants"][0]["summary"]["measures"]["stated_intent_pct"]["value"] <= hi
    assert any("Next real-world test" in r for r in j["recommendations"])


def test_message_scenario_is_flagged_on_rules_engine():
    j = c.post("/api/study", json={"engine": "rules", "n": 30, "scenarios": [
        {"name": "Plain", "price": 10}, {"name": "Ad", "price": 10, "message": "توصيل في 30 دقيقة"}]}).json()
    assert any("does not read ad messages" in r for r in j["variants"][1]["summary"]["confidence"]["reasons"])


def test_decision_report_has_15_sections_and_simulated_label():
    j = c.post("/api/study", json={"engine": "rules", "n": 40}).json()
    h = c.get(f"/api/runs/{j['run_id']}/report").text
    for i in range(1, 16):
        assert f"<h2>{i}. " in h
    assert "Not a survey of real people" in h


def test_cached_demo_loads_with_arabic_text():
    r = c.get("/api/demo")  # read as UTF-8 regardless of the OS locale (cp1252 on Windows broke this)
    assert r.status_code == 200
    assert any("\u0600" <= ch <= "\u06ff" for ch in r.json()["personas"][0]["name"]), "persona names are Arabic"
