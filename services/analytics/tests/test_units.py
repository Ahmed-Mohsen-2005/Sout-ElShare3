"""Task M3-10: direct unit tests for helper functions that other tests only reach indirectly
(behavioural maths, social rules, metric and financial helpers, scenario validation, clustering)."""
import math

import pytest

from services.analytics import business as B
from services.analytics import clustering as K
from services.analytics import pricing as P
from services.analytics import stats
from services.analytics.analysis import bootstrap_ci, interested_in_offer, recommend, summarize
from services.simulation.behavior import model as M
from services.simulation.creative import storyboard as SB
from services.simulation.scenarios.engine import _price
from services.simulation.scenarios.types import check_values
from services.simulation.social import dynamics as D
from services.simulation.tests.conftest import make_brief


# ---------- behaviour model ----------

def test_clamp_logistic_logit():
    assert M.clamp(5, 0, 1) == 1 and M.clamp(-5, 0, 1) == 0 and M.clamp(0.3, 0, 1) == 0.3
    assert M.logistic(0) == 0.5 and M.logistic(1000) == 1 / (1 + math.exp(-30))  # clamped, no overflow
    for p in (0.1, 0.5, 0.9):
        assert abs(M.logistic(M.logit(p)) - p) < 1e-12
    assert math.isfinite(M.logit(0)) and math.isfinite(M.logit(1))


def test_intent_mapping_is_monotone_and_bounded():
    vals = [M.intent_from_u(u / 10) for u in range(-50, 51)]
    assert vals == sorted(vals) and min(vals) == 1 and max(vals) == 5
    assert M.intent_from_u(M.INTEREST_THRESHOLD_U + 1e-9) == 4 and M.intent_from_u(M.INTEREST_THRESHOLD_U - 1e-6) == 3
    assert [M.intent_to_decision(i) for i in range(1, 6)] == ["no", "no", "maybe", "interested", "interested"]


def test_monthly_cost_by_unit():
    b = make_brief(purchases_per_month=4, delivery_fee=2, pack_size=2)
    assert M.monthly_cost(10, b) == (10 + 2) * 4 / 2
    assert M.monthly_cost(10, make_brief(purchases_per_month=0)) == 10 * 0.25  # floor of 0.25 purchases a month
    assert M.monthly_cost(30, make_brief(unit="per_month")) == 30
    assert M.monthly_cost(1200, make_brief(unit="one_time")) == 100


def test_burden_is_capped_and_scales_with_income_shock(people):
    p = people[0]
    b = make_brief()
    o = M.offer_terms(b)
    x = M._burden(p, b, 10, o, M.DEFAULT)
    assert x == min(M.DEFAULT.burden_cap, M.monthly_cost(10, b, o) / max(p["cat_budget"], 1))
    shock = make_brief(income_shock_pct=-50)
    assert abs(M._burden(p, shock, 10, M.offer_terms(shock), M.DEFAULT) - min(M.DEFAULT.burden_cap, 2 * x)) < 1e-9
    assert M._burden(p, b, 1e9, o, M.DEFAULT) == M.DEFAULT.burden_cap


# ---------- social rules ----------

def test_household_weight_and_information_rule():
    assert D.household_weight({"hh_size": 1}) == 0
    assert D.household_weight({"hh_size": 3}) == D.HOUSEHOLD_W * 2 / 4
    assert D.household_weight({"hh_size": 12}) == D.HOUSEHOLD_W  # capped
    assert D.carries_information({"objection": "price_too_high"}) and not D.carries_information({"objection": "no_internet"})
    assert D.exposure_probability(0) == 0.3 and D.exposure_probability(1) == 1


# ---------- scenario validation ----------

def test_check_values():
    assert check_values({"price": 10, "channel": "online"}) == []
    errs = check_values({"price": -1, "discount_pct": 95, "channel": "fax", "positioning": "x", "delivery_days": True})
    joined = " ".join(errs)
    for k in ("price=-1", "discount_pct=95", "channel must be", "positioning must be", "delivery_days must be a number",
              "needs list_price"):
        assert k in joined
    assert _price({"price": 10}) == {"price": 10, "list_price": 10}
    assert _price({"list_price": 20, "discount_pct": 25, "price": 99})["price"] == 15


# ---------- metric helpers ----------

def test_quantile_and_bootstrap_ci():
    assert stats.quantile([], 0.5) is None
    assert stats.quantile([1, 2, 3, 4], 0.5) == 2.5 and stats.quantile([7], 0.9) == 7
    assert bootstrap_ci([]) == [0, 0]
    lo, hi = bootstrap_ci([1] * 30 + [0] * 70)
    assert lo < 30 < hi


def test_interest_falls_back_for_model_1_reactions():
    assert interested_in_offer({"intent": 1, "scores": {"interest": 0.7}})
    assert not interested_in_offer({"intent": 5, "scores": {"interest": 0.2}})
    assert interested_in_offer({"intent": 3}) and not interested_in_offer({"intent": 2})


def test_price_grid_helpers():
    assert P.nice_step(20) == 1 and P.nice_step(500) == 20
    g = P.grid(10)
    assert g[0] == 0 and g[-1] == 20 and len(g) == 21
    pos = sorted([5, 10, 15])
    assert P._accept_sorted(pos, 4, 10) == 0.5 == P.acceptance([5, 10, 15, 0], 10)


def test_recommend_keeps_legacy_strings(people, run):
    brief, v = run
    sm = summarize(people, v, brief, deep=False)
    recs = recommend([sm, sm], [brief, {**brief, "scenario_name": "Copy"}])
    assert all(isinstance(r, str) for r in recs) and recs[0].startswith("Stated intent")
    assert any("Next real-world test" in r for r in recs)


# ---------- financial helpers ----------

def test_monthly_cohort_helper():
    av = B.resolve(make_brief(), {"retention_monthly_pct": 50, "horizon_months": 3})
    rows = B._monthly(100, av, "per_purchase")
    assert [r["buyers"] for r in rows] == [100, 50, 25] and [r["units"] for r in rows] == [400, 200, 100]
    assert [r["units"] for r in B._monthly(100, av, "per_month")] == [100, 50, 25]
    assert B._num(None) is None and B._num("3") == 3.0


# ---------- clustering ----------

def test_clustering_primitives():
    assert K.normalise("أحسنُ سعرٍ 100%!") == "احسن سعر"
    vecs, method = K.embed(["السعر غالي", "السعر غالي جدا", "مفيش انترنت", "الانترنت ضعيف"])
    assert "TF-IDF" in method
    for v in vecs:
        assert abs(math.sqrt(sum(x * x for x in v.values())) - 1) < 1e-9
    labels = K.kmeans(vecs, [1, 1, 1, 1], 2)
    assert labels[0] == labels[1] and labels[2] == labels[3] and labels[0] != labels[2]
    assert K.kmeans(vecs, [1, 1, 1, 1], 2) == labels  # seeded
    sim = [[K._dot(a, b) for b in vecs] for a in vecs]
    assert K.silhouette(sim, labels) > K.silhouette(sim, [0, 1, 0, 1])


# ---------- storyboard rubric ----------

def test_storyboard_adjust_bounds():
    dims = {k: 0.5 for k in ("clarity", "language_ambiguity", "relevance", "credibility", "emotional_appeal",
                             "differentiation", "purchase_motivation", "comprehension", "memorability_proxy")}
    so = {"brand_missing": True, "brand_late": False, "fast_voiceover_scenes": [1, 2, 3, 4], "duration_s": 200}
    d = SB.adjust(dims, so)
    assert all(0 <= v <= 1 for v in d.values())
    assert d["memorability_proxy"] == 0.35 and d["clarity"] == round(0.5 - 0.15 - 0.15, 3)
    blocks, text = SB.prompt_blocks([{"text": "a", "duration_s": 3}], [{"media_type": "image/png", "data": "x"}] * 9)
    assert len(blocks) == SB.MAX_FRAMES and text.startswith("Storyboard")


def test_business_rejects_nothing_silently():
    with pytest.raises(KeyError):
        B.resolve(make_brief(), {})["not_an_assumption"]
