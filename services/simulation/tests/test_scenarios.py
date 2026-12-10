"""M3-04 / M3-10: scenario variable validation, versions and fair multi-scenario comparison."""
import asyncio

import pytest

from services.analytics.analysis import confidence, summarize
from services.simulation.scenarios.engine import build_briefs, run_scenarios, scenario_version
from services.simulation.scenarios.types import TYPES, ScenarioError, infer_types, validate

BASE = {"product": "تطبيق توصيل بقالة", "category": "food", "unit": "per_purchase", "purchases_per_month": 4,
        "channel": "online", "price": 10}
CTX = {"category_label": "Food & groceries", "city": "المنصورة", "conversion_rate": 0.3, "seed": 7}


def test_every_blueprint_scenario_type_is_registered():
    assert set(TYPES) == {"price_change", "discount_promotion", "bundle_pack_size", "product_feature", "quality_claim",
                          "packaging", "brand_name", "slogan", "advertisement", "delivery_fee", "delivery_speed",
                          "return_policy", "distribution_channel", "competitor_entry", "economic_shock", "positioning"}


@pytest.mark.parametrize("offer,types,msg", [
    ({"price": -1}, ["price_change"], "outside"),
    ({"discount_pct": 95, "list_price": 10}, ["discount_promotion"], "outside"),
    ({"discount_pct": 20}, ["discount_promotion"], "needs list_price"),
    ({"channel": "pigeon"}, ["distribution_channel"], "channel must be"),
    ({"positioning": "cheap"}, ["positioning"], "positioning must be"),
    ({"product": "other"}, [], "define the study"),
    ({"unit": "per_month"}, [], "define the study"),
    ({"price": 8, "delivery_fee": 5}, ["price_change"], "keep non-tested variables fixed"),
    ({"price": 8}, ["teleport"], "unknown scenario type"),
    ({"colour": "red"}, [], "not scenario variables"),
    ({"brand_familiarity": "high"}, ["brand_name"], "must be a number"),
])
def test_invalid_scenarios_are_rejected_with_the_reason(offer, types, msg):
    with pytest.raises(ScenarioError, match=msg):
        validate(BASE, {**BASE, **offer}, types)


def test_changed_variables_and_inferred_types():
    changed, types = validate(BASE, {**BASE, "delivery_fee": 5, "delivery_days": 1})
    assert changed == {"delivery_fee": 5, "delivery_days": 1} and sorted(types) == ["delivery_fee", "delivery_speed"]
    assert infer_types({"message": "x"}) == ["slogan"]
    changed, types = validate(BASE, {**BASE, "competitor_price": 7, "competitor_strength": 0.6, "reference_price": 9},
                              ["competitor_entry"])
    assert set(changed) == {"competitor_price", "competitor_strength", "reference_price"}


def test_briefs_hold_non_tested_variables_fixed_and_are_versioned():
    scen = [{"name": "Baseline"}, {"name": "Promo", "offer": {"discount_pct": 20, "list_price": 10}, "types": ["discount_promotion"]},
            {"name": "Fast", "offer": {"delivery_days": 1}, "types": ["delivery_speed"]},
            {"name": "Shock", "offer": {"income_shock_pct": -20}, "types": ["economic_shock"], "hypothetical": True}]
    b = build_briefs(BASE, scen, CTX)
    assert [x["scenario_id"] for x in b] == ["S0", "S1", "S2", "S3"] and b[0]["changed_variables"] == {}
    assert b[1]["price"] == 8 and b[1]["changed_variables"] == {"discount_pct": 20, "price": 8}
    assert b[2]["changed_variables"] == {"delivery_days": 1} and b[3]["hypothetical"]
    assert len({x["price_scale"] for x in b}) == 1
    for x in b[1:]:
        same = {k for k in ("product", "category", "unit", "purchases_per_month", "channel")}
        assert all(x[k] == b[0][k] for k in same)
    v1 = b[2]["version"]
    assert v1 == build_briefs(BASE, scen, CTX)[2]["version"]
    scen[2]["offer"] = {"delivery_days": 2}
    assert build_briefs(BASE, scen, CTX)[2]["version"] != v1
    assert scenario_version({}, {"a": 1}) == scenario_version({}, {"a": 1})
    with pytest.raises(ScenarioError, match="duplicate"):
        build_briefs(BASE, [{"name": "A"}, {"name": "A", "offer": {"price": 5}}], CTX)
    with pytest.raises(ScenarioError, match="scenario 'Bad'"):
        build_briefs(BASE, [{"name": "A"}, {"name": "Bad", "offer": {"price": 5, "channel": "store"}, "types": ["price_change"]}], CTX)


@pytest.fixture(scope="module")
def result(people):
    scen = [{"name": "10 EGP"}, {"name": "5 EGP", "offer": {"price": 5}, "types": ["price_change"]},
            {"name": "WhatsApp", "offer": {"channel": "delivery"}, "types": ["distribution_channel"]},
            {"name": "Returns", "offer": {"return_days": 14}, "types": ["return_policy"]}]
    return asyncio.run(run_scenarios(people, build_briefs(BASE, scen, CTX), rounds=3, repeats=3, seed=7))


def test_scenarios_share_one_population_and_common_random_numbers(people, result):
    vs = result["variants"]
    assert len(vs) == 4 and all(set(v["rounds"][0]) == {p["id"] for p in people} for v in vs)
    for pid in list(vs[0]["rounds"][0])[:20]:
        noises = {v["rounds"][0][pid]["drivers"]["noise"] for v in vs}
        assert len(noises) == 1, "same behavioural draw for an agent in every scenario"
    # the price cut can only help any agent's first reaction, all else equal
    assert all(vs[1]["rounds"][0][a]["intent"] >= vs[0]["rounds"][0][a]["intent"] for a in vs[0]["rounds"][0])


def test_repeats_comparison_and_ranking(result):
    cmp = result["comparison"]
    rows = {r["scenario_id"]: r for r in cmp["rows"]}
    assert sorted(r["rank"] for r in cmp["rows"]) == [1, 2, 3, 4] and cmp["ranking"][0] == cmp["top_scenario"]
    assert 0 <= cmp["top_rank_stability_pct"] <= 100
    cut = rows["S1"]["vs_baseline"]
    assert cut["lower_pts"] <= cut["diff_pts"] <= cut["upper_pts"] and cut["diff_pts"] >= 0
    assert len(cut["repeat_diffs_pts"]) == 3 and "paired bootstrap" in cut["method"]
    for v in result["variants"]:
        sm = v["summary"]
        assert sm["stability"]["runs"] == 3 and sm["repeat_metrics"]["interest_pct"]["runs"] == 3
        assert sm["confidence"]["label"] in ("moderate", "low")
    assert set(result["versions"]["scenario_versions"]) == {"S0", "S1", "S2", "S3"}


def test_unassessed_ad_message_is_flagged_for_every_engine(people):
    b = build_briefs(BASE, [{"name": "Plain"}, {"name": "Ad", "offer": {"message": "توصيل في 30 دقيقة"}, "types": ["slogan"]}], CTX)
    from services.simulation.simulate import run_variant
    v = asyncio.run(run_variant(people[:30], b[1], 1, "rules", seed=1))
    sm = summarize(people[:30], v, b[1])
    assert sm["message_assessed"] is False
    c = confidence(sm, {"sd": 1, "runs": 3}, 30, "published", "llm", False)
    assert any("not scored by the behaviour model" in r for r in c["reasons"])
