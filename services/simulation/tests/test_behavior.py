"""M3-01 / M3-02 / M3-10: behaviour model functions and the 9.4 structured reaction contract."""
import asyncio
import math

import pytest

from services.api.app import schemas as S
from services.simulation.behavior import model as M
from services.simulation.consumers.contract import agent_reaction, opinion_state, structured_response
from services.simulation.simulate import first_reaction, run_variant
from services.simulation.tests.conftest import make_brief


# --- reference implementation: behavioural model 1 as it was before M3-02 (copied, not imported)
def _v1_sens(p):
    return 0.6 + 0.8 * p["food_insecure"] + 0.4 * (p["quintile"] <= 2) - 0.3 * (p["quintile"] == 5)


def _v1_fit(p, b):
    c, ch = b["category"], b["channel"]
    f = 0.9 + {"food": 0.35 * (p["hh_size"] >= 5),
               "education": 0.8 * (p["children"] > 0) - 0.6 * (p["children"] == 0)}.get(c, 0.0)
    if ch in ("online", "delivery"):
        # one change since model 1: the time-poor term follows employment, not gender (bias audit B-05)
        f += 0.3 * p["online_daily"] + 0.4 * p["employed"] + (0.35 if p["urban"] else -0.55) - 0.4 * (p["age"] >= 60)
    elif ch == "store":
        f += 0.15 if p["urban"] else -0.2
    return f + 0.25 * (p["quintile"] >= 4)


def _v1_utility(p, b, price, noise):
    if b["channel"] == "online" and not p["internet"]:
        return -1.2 + noise * 0.5
    scale, ref = max(b["price_scale"], 1), b.get("reference_price")
    if b["unit"] == "one_time":
        burden = min(4.0, price / max(3 * p["hh_exp_now"], 1))
    else:
        mc = price * max(0.25, b["purchases_per_month"]) if b["unit"] == "per_purchase" else price
        burden = min(4.0, mc / max(p["cat_budget"], 1))
    gap = max(0.0, price - ref) / scale if ref is not None else 0.4 * price / scale
    return _v1_fit(p, b) + noise - _v1_sens(p) * (0.9 * price / scale + 2.5 * burden + 0.8 * gap)


@pytest.mark.parametrize("kw", [{}, {"channel": "store"}, {"channel": "delivery", "reference_price": 7},
                                {"category": "education", "unit": "per_month", "price": 600, "price_scale": 800},
                                {"unit": "one_time", "price": 9000, "price_scale": 12000, "channel": "any"}])
def test_model_2_equals_model_1_on_the_original_offer_fields(people, kw):
    b = make_brief(**kw)
    for p in people:
        for noise in (-0.5, 0.0, 0.7):
            assert M.utility(p, b, b["price"], noise)[0] == pytest.approx(_v1_utility(p, b, b["price"], noise), abs=1e-9)


def test_intent_mapping_and_threshold():
    assert M.intent_from_u(M.INTEREST_THRESHOLD_U + 1e-6) == 4
    assert M.intent_from_u(M.INTEREST_THRESHOLD_U - 0.01) == 3
    assert M.intent_from_u(-50) == 1 and M.intent_from_u(50) == 5
    assert [M.intent_to_decision(i) for i in (1, 2, 3, 4, 5)] == ["no", "no", "maybe", "interested", "interested"]


def test_utility_falls_with_price_and_wtp_is_the_interest_threshold(people):
    b = make_brief(channel="delivery")
    for p in people[:30]:
        us = [M.utility(p, b, x, 0.1)[0] for x in (0, 5, 10, 20)]
        assert us == sorted(us, reverse=True)
        w = M.willingness_to_pay(p, b, 0.1)
        if 0 < w < b["price_scale"] * 4:
            # willingness_to_pay rounds (to 0.1, or to the nearest EGP once the price scale
            # reaches 20), so the figure it returns can sit just above the true crossing. Step
            # back one rounding unit before asserting the agent is still interested: at w * 0.98
            # this was really asserting that the rounding is smaller than 2% of the price, which
            # does not hold for small prices. Raised with M3; M2 does not edit this module.
            step = 0.1 if b["price_scale"] < 20 else 1.0
            assert M.utility(p, b, max(0.0, w - step), 0.1)[0] >= M.INTEREST_THRESHOLD_U - 1e-6
            assert M.utility(p, b, w * 1.05 + 0.2, 0.1)[0] < M.INTEREST_THRESHOLD_U


def _u(p, **kw):
    b = make_brief(channel="delivery", **kw)
    return M.utility(p, b, b["price"], 0.0)[0]


def test_scenario_terms_are_zero_when_unset_and_have_the_documented_sign(people):
    p = next(x for x in people if x["food_insecure"])
    base = _u(p)
    assert _u(p, delivery_days=1) > _u(p, delivery_days=6) > base - 1e-9
    assert _u(p, return_days=14) > base
    assert _u(p, brand_familiarity=0.8) > base
    assert _u(p, feature_benefit=0.6) > base
    assert _u(p, packaging_appeal=0.9) > base > _u(p, packaging_appeal=0.1)
    assert _u(p, reference_price=12, competitor_price=6, competitor_strength=0.8) < _u(p, reference_price=12)
    assert _u(p, income_shock_pct=-30) < base < _u(p, income_shock_pct=20) + 1e-9
    assert _u(p, delivery_fee=10) < base
    # big packs: lower unit price helps, cash up front hurts the food insecure (explicit liquidity term)
    parts = M.utility(p, make_brief(channel="delivery", pack_size=3, price=27), 27, 0.0)[1]
    assert parts["extra"]["liquidity"] < 0
    assert M.utility(p, make_brief(), 10, 0.0)[1]["extra"] == {}


def test_economic_shock_changes_a_multiplier_not_the_persona(people):
    p = dict(people[0])
    before = dict(p)
    M.evaluate(p, make_brief(income_shock_pct=-40, price_level_shock_pct=30, reference_price=8), 0.0)
    assert p == before


def test_evaluation_is_internally_consistent(people):
    for kw in ({}, {"reference_price": 8}, {"unit": "one_time", "price": 5000, "price_scale": 5000}):
        b = make_brief(**kw)
        for p in people:
            ev = M.evaluate(p, b, 0.2)
            assert ev["decision"] == M.intent_to_decision(ev["intent"])
            assert all(v is None or 0 <= v <= 1 for v in ev["scores"].values())
            if ev["intent"] >= 4:
                assert ev["objections"] == [] and ev["objection"] == "none" and ev["scores"]["interest"] >= 0.5
            else:
                assert ev["objections"] and ev["objection"] == ev["objections"][0]
            assert (ev["scores"]["brand_pref"] is None) == (b["reference_price"] is None)
            assert (ev["scores"]["retention"] is None) == (b["unit"] == "one_time")
            assert ev["scores"]["comprehension"] is None  # no creative in the offer: not modelled, never invented
            if not p["internet"]:
                assert ev["objections"] == ["no_internet"]


def test_common_random_numbers_across_scenarios(people):
    p = people[5]
    r1, n1 = first_reaction(p, make_brief(price=10), seed=11)
    r2, n2 = first_reaction(p, make_brief(price=5), seed=11)
    assert n1 == n2 and r1["shares_with_friends"] == r2["shares_with_friends"]
    assert r2["intent"] >= r1["intent"]
    assert first_reaction(p, make_brief(price=10), seed=12)[1] != n1


def test_coefficients_can_be_perturbed_for_sensitivity(people):
    p = people[0]
    b = make_brief(channel="store")
    hi = M.with_coefficients(pain_price=1.8)
    assert M.utility(p, b, 10, 0.0, hi)[0] < M.utility(p, b, 10, 0.0)[0]
    assert set(M.traits_state(p, "food")) == set(M.TRAIT_METHODS)


def test_structured_reactions_validate_against_the_shared_schemas(people):
    b = make_brief(reference_price=9)
    v = asyncio.run(run_variant(people, b, 3, "rules", seed=7))
    assert len(v["rounds"]) == 4 and v["versions"]["behavioral_model"] == M.MODEL_VERSION
    for rnd, rr in enumerate(v["rounds"]):
        for pid, r in rr.items():
            sr = S.StructuredResponse.model_validate(structured_response(r, "per_purchase"))
            assert sr.evidence_status == "rules_generated" and sr.willingness_to_pay.calibration_status == "uncalibrated"
            assert "willingness_to_pay_not_directly_observed" in sr.uncertainty_flags
            S.AgentReaction.model_validate(agent_reaction("run-1", "S0", rnd, r, "per_purchase"))
            prev = v["rounds"][rnd - 1][pid] if rnd else None
            o = S.OpinionState.model_validate(opinion_state("run-1", "S0", rnd, r, prev))
            assert o.changed == (prev is not None and prev["intent"] != r["intent"])
            if o.changed:
                assert o.change_reason


def test_legacy_reaction_still_maps(people):
    old = {"agent_id": "A-001", "decision": "no", "intent": 2, "wtp_egp": 3, "reason": "غالي", "objection": "price_too_high",
           "shares_with_friends": False, "influenced_by": []}
    sr = S.StructuredResponse.model_validate(structured_response(old, "per_purchase"))
    assert sr.objections == ["price_too_high"] and sr.interest_score is None


def test_herding_control_and_reproducibility(people):
    b = make_brief()
    a = asyncio.run(run_variant(people, b, 3, "rules", seed=9))
    c = asyncio.run(run_variant(people, b, 3, "rules", seed=9))
    assert a["rounds"] == c["rounds"]
    for t in range(1, 4):
        for pid, r in a["rounds"][t].items():
            assert abs(r["intent"] - a["rounds"][t - 1][pid]["intent"]) <= 1
            if r["intent"] != a["rounds"][t - 1][pid]["intent"]:
                cause = r["state"]["change_reason"]  # every change records why (blueprint 7.3)
                assert cause.startswith("word of mouth") == bool(r["influenced_by"])
                assert r["reason"] != a["rounds"][t - 1][pid]["reason"], "a changed agent must not keep its old words"
    assert not math.isnan(a["herding"]["diversity_drop_pct"])
