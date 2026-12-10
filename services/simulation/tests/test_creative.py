"""Task M3-11: creative assessment, fatigue and comparison of ads on one population."""
import asyncio

import pytest

from services.llm.provider import FakeProvider
from services.simulation.behavior.model import creative_appeal, offer_terms
from services.simulation.creative.assess import (CreativeObservations, apply_fatigue, assess, fatigue_curve, observe, score)
from services.simulation.creative.compare import compare_creatives
from services.simulation.tests.conftest import make_brief
from services.simulation.tests.test_scenarios import BASE, CTX

PLAIN = {"name": "Plain", "brand_name": "سلة",
         "message": "سلة بتوصلك البقالة لحد البيت في ساعة، التوصيل مجاني والاسترجاع مضمون. 10 جنيه بس."}
HYPE = {"name": "Hype", "brand_name": "سلة",
        "message": "Download the app now! أحسن app في مصر رقم 1 ومفيش زيه، use promo code SALLA وخد cashback على كل order "
                   "تعمله دلوقتي من غير ما تتعب نفسك وتنزل الشارع في الحر ده كله"}


def run(coro):
    return asyncio.run(coro)


def test_observations_pick_up_cues():
    o = observe(HYPE)
    assert "احسن" in o["superlatives"] and {"app", "promo", "cashback"} <= set(o["jargon"])
    assert o["latin_share"] > 0.2 and not o["price_mentioned"] and o["long_sentences"]
    p = observe(PLAIN)
    assert p["price_mentioned"] and p["brand_mentioned"] and "مضمون" in p["proof"] and not p["superlatives"]


def test_rubric_orders_plain_above_hype_and_stays_in_range():
    a, b = run(assess(PLAIN)), run(assess(HYPE))
    for x in (a, b):
        assert all(0 <= v <= 1 for v in x["dimensions"].values())
        assert x["method_key"] == "heuristic" and x["status"] == "assumption"
        assert any("proxy" in l for l in x["limitations"])
    da, db = a["dimensions"], b["dimensions"]
    assert da["clarity"] > db["clarity"] and da["credibility"] > db["credibility"]
    assert db["language_ambiguity"] > da["language_ambiguity"]
    assert any(s["original"] == "احسن" for s in b["suggestions"])


def test_assessment_feeds_the_behaviour_model(people):
    a = run(assess(PLAIN))
    o = offer_terms(make_brief(message=PLAIN["message"], creative=a))
    comp, appeal = creative_appeal(people[0], o)
    assert 0 <= comp <= 1 and appeal != 0
    assert creative_appeal(people[0], offer_terms(make_brief()))[0] is None  # no creative: nothing invented


def test_image_without_llm_is_flagged_not_read():
    a = run(assess({**PLAIN, "image": {"media_type": "image/png", "data": "iVBORw0KGgo="}}))
    assert any("image was not read" in l for l in a["limitations"])


def test_llm_observations_are_merged_but_never_set_scores():
    seen = {}

    def responder(model, user, fmt):
        seen["user"] = user
        assert fmt is CreativeObservations
        return {"main_message": "توصيل سريع", "claims": [{"text": "أسرع توصيل", "supported": False}],
                "confusing_phrases": [{"phrase": "لحد البيت", "why": "ambiguous"}],
                "negative_interpretations": ["ممكن يكون غالي"], "positive_interpretations": ["مريح"],
                "image_observations": ["a green basket"], "text_in_image": "عرض النهارده", "suggestions": []}

    img = {"media_type": "image/png", "data": "iVBORw0KGgo="}
    a = run(assess({**PLAIN, "image": img}, engine="llm", provider=FakeProvider(responder)))
    assert a["method_key"] == "llm_observations+rubric"
    assert isinstance(seen["user"], list) and seen["user"][0]["type"] == "image"  # vision content block
    assert "النهارده" in a["observations"]["urgency"]  # text read from the image joins the rules cues
    rules = run(assess(PLAIN))
    assert a["dimensions"]["credibility"] < rules["dimensions"]["credibility"]  # unsupported claim counted by the rubric
    assert a["dimensions"] == score(a["observations"], a["llm_observations"])  # numbers come only from the rubric
    assert a["interpretations"]["negative"] == ["ممكن يكون غالي"]


def test_llm_failure_falls_back_to_rules():
    a = run(assess(PLAIN, engine="llm", provider=FakeProvider(lambda *x: RuntimeError("down"))))
    assert a["method_key"] == "heuristic" and any("LLM observations failed" in l for l in a["limitations"])
    assert a["dimensions"] == run(assess(PLAIN))["dimensions"]


def test_fatigue_shrinks_toward_neutral():
    a = run(assess(PLAIN))
    f = apply_fatigue(a, 5)
    for k in ("emotional_appeal", "differentiation", "purchase_motivation", "relevance"):
        assert abs(f["dimensions"][k] - 0.5) <= abs(a["dimensions"][k] - 0.5)
    assert f["dimensions"]["clarity"] == a["dimensions"]["clarity"]
    curve = [x["retained"] for x in fatigue_curve(a)]
    assert curve[0] == 1 and curve == sorted(curve, reverse=True)
    assert f["fatigue"]["status"] == "assumption"


@pytest.fixture(scope="module")
def comparison(people):
    return run(compare_creatives(people, BASE, [PLAIN, HYPE], CTX, rounds=2, repeats=2))


def test_two_ads_compared_on_one_population(comparison, people):
    c = comparison
    assert len(c["creatives"]) == 2 and c["status"] == "simulated"
    assert c["versions"]["seed"] == 7
    plain, hype = c["creatives"]
    assert plain["stated_intent_pct"] >= hype["stated_intent_pct"]
    assert c["best"] == plain["creative_id"]
    assert hype["vs_baseline"]["diff_pts"] <= 0
    for r in c["creatives"]:
        assert r["segments"]["Age"] and all("comprehension" in s for s in r["segments"]["Age"])
        assert r["confidence"]["label"] in ("low", "moderate")
    # offline and older agents understand the jargon-heavy ad less
    seg = {s["segment"]: s["comprehension"] for s in hype["segments"]["Internet"]}
    assert seg["Offline"] <= seg["Uses internet"]


def test_comparison_is_reproducible(comparison, people):
    again = run(compare_creatives(people, BASE, [PLAIN, HYPE], CTX, rounds=2, repeats=2))
    assert [r["stated_intent_pct"] for r in again["creatives"]] == [r["stated_intent_pct"] for r in comparison["creatives"]]


def test_compare_needs_two_to_six():
    with pytest.raises(ValueError):
        run(compare_creatives([], BASE, [PLAIN], CTX))
