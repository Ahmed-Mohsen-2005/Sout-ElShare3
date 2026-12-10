"""Task M3-13: video concept / storyboard input for creative tests."""
import asyncio

import pytest

from services.llm.provider import FakeProvider
from services.simulation.creative import storyboard as SB
from services.simulation.creative.assess import assess
from services.simulation.creative.compare import compare_creatives
from services.simulation.tests.test_scenarios import BASE, CTX

EARLY = [{"text": "سلة", "voiceover": "سلة بتوصلك البقالة في ساعة", "visual": "logo on a green basket", "duration_s": 4},
         {"text": "توصيل مجاني", "voiceover": "التوصيل مجاني", "visual": "rider at the door", "duration_s": 4},
         {"text": "10 جنيه بس", "voiceover": "كل ده بعشرة جنيه", "visual": "price card", "duration_s": 4}]
LATE = [{"voiceover": "يوم طويل في الشغل والبيت محتاج حاجات كتير قوي ومفيش وقت خالص تنزل تشتري أي حاجة من السوق",
         "visual": "tired mother", "duration_s": 3},
        {"voiceover": "والزحمة في كل حتة", "visual": "traffic", "duration_s": 10},
        {"voiceover": "الحل؟", "visual": "phone", "duration_s": 10},
        {"text": "سلة", "voiceover": "سلة", "visual": "logo", "duration_s": 12}]


def run(c):
    return asyncio.run(c)


def test_storyboard_observations():
    e, l = SB.observe(EARLY, "سلة"), SB.observe(LATE, "سلة")
    assert e["scenes"] == 3 and e["duration_s"] == 12 and e["brand_first_scene"] == 1 and e["price_scene"] == 3
    assert not e["brand_late"] and not e["fast_voiceover_scenes"]
    assert l["brand_late"] and l["brand_first_s"] == 23 and l["fast_voiceover_scenes"] == [1] and l["duration_s"] == 35
    assert SB.observe(EARLY, "تموينة")["brand_missing"]


def test_storyboard_rubric_and_suggestions():
    a = run(assess({"name": "early", "brand_name": "سلة", "storyboard": EARLY}))
    b = run(assess({"name": "late", "brand_name": "سلة", "storyboard": LATE}))
    assert a["rubric"].endswith("+storyboard-1.0")
    assert a["dimensions"]["memorability_proxy"] > b["dimensions"]["memorability_proxy"]
    assert a["dimensions"]["clarity"] > b["dimensions"]["clarity"]
    reasons = " ".join(s["reason"] for s in b["suggestions"])
    assert "late branding" in reasons and "words a second" in reasons and "long for social" in reasons
    assert any("video files are not read" in x for x in a["limitations"])
    assert a["observations"]["price_mentioned"]  # storyboard text feeds the text cues


def test_invalid_storyboards_fail_before_any_call():
    calls = []
    fake = FakeProvider(lambda *x: calls.append(x) or {"main_message": "x"})
    for bad in ([], [{"duration_s": 3}], [{"text": "x", "duration_s": 0}], [{"text": "x"}] * 21):
        with pytest.raises(ValueError):
            run(assess({"storyboard": bad}, engine="llm", provider=fake))
    assert not calls


def test_frames_go_to_vision_as_image_blocks():
    seen = {}
    frame = {"media_type": "image/jpeg", "data": "/9j/4AAQ"}

    def responder(model, user, fmt):
        seen["user"] = user
        return {"main_message": "fast grocery delivery"}

    a = run(assess({"brand_name": "سلة", "storyboard": EARLY, "frames": [frame] * 8}, engine="llm", provider=FakeProvider(responder)))
    blocks = seen["user"]
    assert [b["type"] for b in blocks] == ["image"] * SB.MAX_FRAMES + ["text"]
    assert "Storyboard" in blocks[-1]["text"] and a["method_key"] == "llm_observations+rubric"
    rules = run(assess({"brand_name": "سلة", "storyboard": EARLY, "frames": [frame]}))
    assert any("key frames were not read" in x for x in rules["limitations"])


def test_two_video_concepts_compared(people):
    res = run(compare_creatives(people, BASE, [{"name": "Early brand", "brand_name": "سلة", "storyboard": EARLY},
                                               {"name": "Late brand", "brand_name": "سلة", "storyboard": LATE}], CTX, repeats=1))
    assert len(res["creatives"]) == 2
    assert res["creatives"][0]["dimensions"]["memorability_proxy"] > res["creatives"][1]["dimensions"]["memorability_proxy"]
