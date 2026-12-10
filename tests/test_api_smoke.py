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
        assert len(v["rounds"]) == 3  # round 0 + 2 word-of-mouth rounds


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
