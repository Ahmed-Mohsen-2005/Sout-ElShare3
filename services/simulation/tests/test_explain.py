"""M3-02: Claude writes the words only; a mismatch check guarantees it cannot change a computed result."""
import asyncio
import re

import pytest

from services.llm import FakeProvider, set_provider
from services.simulation.consumers.explain import AgentExplanation, Explainer, check_explanation, numbers_in
from services.simulation.simulate import run_variant
from services.simulation.tests.conftest import make_brief

AGENT = re.compile(r"### agent_id: (\S+)\n(?:.*\n)*?Computed decision: (\w+)")


def responder(mode):
    def answer(model, user, fmt):
        items = []
        for aid, dec in AGENT.findall(user):
            stance, reason = dec, "بصراحة العرض ده مناسب لظروفي دلوقتي."
            if mode == "flip":
                stance = "interested" if dec != "interested" else "no"
            elif mode == "number":
                reason = "هدفع 9999 جنيه من غير تفكير."
            items.append({"agent_id": aid, "stance": stance, "reason": reason})
        return {"items": items}
    return answer


@pytest.fixture(autouse=True)
def clean():
    Explainer.cache.clear()
    yield
    set_provider(None)
    Explainer.cache.clear()


def _numbers(v):
    return [{k: (r["intent"], r["decision"], r["wtp_egp"], r["objection"], r["scores"]) for k, r in rr.items()} for rr in v["rounds"]]


def test_llm_text_cannot_change_any_number(people):
    b = make_brief(reference_price=9)
    rules = asyncio.run(run_variant(people, b, 3, "rules", seed=5))
    fake = FakeProvider(responder("ok"))
    set_provider(fake)
    llm = asyncio.run(run_variant(people, b, 3, "llm", seed=5))
    assert _numbers(rules) == _numbers(llm)
    r0 = llm["rounds"][0]
    assert all(r["text_engine"] == "llm" and r["reason"].startswith("بصراحة") for r in r0.values())
    assert llm["llm_calls"] == len(fake.calls) and llm["llm_fallbacks"] == 0
    assert llm["llm_usage"]["llm_calls"] == len(fake.calls)
    # batched: about one call per 8 agents in round 0, and only changed agents afterwards
    changed = sum(r["intent"] != llm["rounds"][t - 1][k]["intent"] for t in range(1, 4) for k, r in llm["rounds"][t].items())
    assert len(fake.calls) <= -(-len(people) // 8) + changed
    assert all(c["model"] == "claude-haiku-5-5" for c in fake.calls)


@pytest.mark.parametrize("mode,why", [("flip", "stance mismatch"), ("number", "unsupported number")])
def test_mismatching_explanations_are_rejected_and_flagged(people, mode, why):
    set_provider(FakeProvider(responder(mode)))
    v = asyncio.run(run_variant(people[:20], make_brief(), 1, "llm", seed=5))
    for r in v["rounds"][0].values():
        assert r["text_engine"] == "rules" and any(why in f for f in r["text_flags"])
    assert v["explanations"]["explanations_rejected"] >= 20


def test_all_calls_failing_raises_instead_of_pretending(people):
    set_provider(FakeProvider(lambda *a: RuntimeError("down")))
    with pytest.raises(RuntimeError, match="Every LLM call failed"):
        asyncio.run(run_variant(people[:10], make_brief(), 1, "llm", seed=5))


def test_partial_failure_falls_back_to_templates(people):
    n = {"i": 0}

    def flaky(model, user, fmt):
        n["i"] += 1
        return RuntimeError("rate limited") if n["i"] == 1 else responder("ok")(model, user, fmt)
    set_provider(FakeProvider(flaky))
    v = asyncio.run(run_variant(people[:24], make_brief(), 0, "llm", seed=5))
    notes = [r.get("engine_note") for r in v["rounds"][0].values()]
    assert notes.count("rules text fallback (RuntimeError)") == 8 and v["llm_fallbacks"] == 1


def test_cache_reuses_identical_explanations(people):
    fake = FakeProvider(responder("ok"))
    set_provider(fake)
    asyncio.run(run_variant(people[:16], make_brief(), 0, "llm", seed=5))
    first = len(fake.calls)
    v = asyncio.run(run_variant(people[:16], make_brief(), 0, "llm", seed=5))
    assert len(fake.calls) == first and v["explanations"]["explanations_cached"] == 16


def test_check_explanation_rules():
    ok = AgentExplanation(agent_id="A-1", stance="no", reason="السعر 10 جنيه كتير علينا.")
    assert check_explanation(ok, "no", "Price: 10 EGP") is None
    assert "unsupported" in check_explanation(ok, "no", "Price: 12 EGP")
    assert "stance" in check_explanation(ok, "maybe", "Price: 10 EGP")
    refuse = AgentExplanation(agent_id="A-1", stance="interested", reason="مش هشتري الحاجة دي.")
    assert "refuses" in check_explanation(refuse, "interested", "")
    buy = AgentExplanation(agent_id="A-1", stance="no", reason="أكيد هجرب.")
    assert "commits" in check_explanation(buy, "no", "")
    assert check_explanation(AgentExplanation(agent_id="A", stance="no", reason="too expensive"), "no", "") == "no Arabic text"
    assert numbers_in("دفعت ١٥ جنيه و 2,500") == {15.0, 2500.0}
