"""Task M3-08: financial formulas checked against hand calculations; honesty of missing inputs."""
import pytest

from services.analytics import business as B
from services.analytics.analysis import summarize
from services.analytics.results import business_results
from services.api.app import schemas as S
from services.simulation.tests.conftest import make_brief


def _summary(stated=20, ci=(15, 25), n=200):
    return {"n": n, "measures": {"stated_intent_pct": {"value": stated}}, "interested_ci": list(ci),
            "segments": {"Area": [{"segment": "Urban", "n": 120, "interested_pct": 30, "ci": [22, 38], "supported": True},
                                  {"segment": "Rural", "n": 80, "interested_pct": 5, "ci": [1, 10], "supported": True},
                                  ]},
            "price_curve": [{"price": 0, "accept_pct": 90}, {"price": 10, "accept_pct": 40}, {"price": 20, "accept_pct": 10}],
            "objections": [{"label": "السعر غالي", "pct": 30}], "herding": {"flag": False},
            "confidence": {"label": "moderate"}}


FULL = {"unit_cost": 6, "variable_cost_per_unit": 1, "variable_cost_pct": 10, "fixed_costs_per_month": 2000,
        "reachable_audience": 10000, "coverage_pct": 50, "conversion_rate": 0.3, "retention_monthly_pct": 50,
        "horizon_months": 3, "launch_costs": 500}


def test_unit_economics_by_hand():
    av = B.resolve(make_brief(price=10), {**FULL, "vat_pct": 14})
    ue = B.unit_economics(av)
    net = 10 / 1.14
    assert ue["net_price"] == round(net, 2)
    assert ue["contribution_per_unit"] == round(net * 0.9 - 6 - 1, 2)
    no_vat = B.unit_economics(B.resolve(make_brief(price=10), FULL))  # VAT not given: not applied
    assert no_vat["net_price"] == 10 and no_vat["contribution_per_unit"] == 2.0 and no_vat["margin_pct"] == 20.0


def test_projection_by_hand():
    av = B.resolve(make_brief(price=10, purchases_per_month=4), FULL)
    p = B.projection(20, av, "per_purchase", 0.3)
    buyers1 = 10000 * 0.5 * 0.2 * 0.3  # 300
    assert p["buyers_month1"] == buyers1
    units = [buyers1 * 0.5 ** (m - 1) * 4 for m in (1, 2, 3)]  # 1200, 600, 300
    assert [r["units"] for r in p["months"]] == units
    assert p["revenue_total"] == sum(units) * 10
    profit = [u * 2.0 - 2000 for u in units]
    profit[0] -= 500
    assert [r["profit"] for r in p["months"]] == profit
    assert p["profit_total"] == sum(profit)
    assert p["payback_month"] is None  # cumulative never turns positive: -100, -900, -2300


def test_one_time_offer_buys_once():
    av = B.resolve(make_brief(price=100, unit="one_time"), {**FULL, "unit_cost": 40})
    p = B.projection(20, av, "one_time", 0.3)
    assert [r["units"] for r in p["months"]] == [300, 0, 0]


def test_break_even_by_hand():
    av = B.resolve(make_brief(price=10, purchases_per_month=4), FULL)
    be = B.break_even(av, 20, "per_purchase")
    assert be["units_per_month"] == 1000 and be["buyers_needed"] == 250
    assert be["reach_needed"] == round(250 / (0.5 * 0.2 * 0.3))
    assert be["reach_needed_vs_audience"] == round(be["reach_needed"] / 10000, 2)
    loss = B.break_even(B.resolve(make_brief(price=5), FULL), 20, "per_purchase")
    assert loss["units_per_month"] is None and "negative" in loss["note"]


def test_missing_costs_are_missing_not_zero():
    biz = B.business_case(_summary(), make_brief())
    assert biz["assumptions"]["unit_cost"]["source"] == "missing"
    assert biz["unit_economics"]["status"] == "missing"
    assert biz["break_even"]["status"] == "missing"
    base = biz["revenue_scenarios"]["base"]
    assert base["profit_total"] is None and base["contribution_total"] is None
    assert base["audience"] == "per 1,000 people reached"  # no market size is invented
    assert base["revenue_total"] is not None
    states = {i["key"]: i["state"] for i in biz["readiness"]["items"]}
    assert states["unit_economics"] == "missing" and states["real_world_validation"] == "missing"
    assert "not a market forecast" in biz["disclaimer"]


def test_assumption_sources_are_reported():
    av = B.resolve(make_brief(conversion_rate=0.25), {"unit_cost": 3})
    assert av["unit_cost"]["source"] == "user"
    assert av["price"]["source"] == "scenario" and av["conversion_rate"]["value"] == 0.25
    assert av["retention_monthly_pct"]["source"] == "default"
    assert av["conversion_low"]["value"] == 0.125 and av["conversion_high"]["value"] == 0.375


def test_cases_are_ordered_low_base_high():
    biz = B.business_case(_summary(), make_brief(price=10), FULL)
    rs = biz["revenue_scenarios"]
    assert rs["low"]["revenue_total"] <= rs["base"]["revenue_total"] <= rs["high"]["revenue_total"]
    assert rs["low"]["inputs"]["stated_intent_pct"] == 15 and rs["high"]["inputs"]["stated_intent_pct"] == 25


def test_segment_opportunity_and_price_volume():
    biz = B.business_case(_summary(), make_brief(price=10), FULL)
    seg = biz["segment_opportunity"]["rows"]
    assert seg[0]["segment"] == "Urban" and seg[0]["index"] == 150
    assert seg[0]["buyers_per_1000_reached"] == 1000 * 0.5 * 0.3 * 0.3
    pv = biz["price_volume"]
    assert [r["price"] for r in pv["rows"]] == [10, 20]  # price 0 is skipped
    r10 = pv["rows"][0]
    assert r10["buyers_per_1000_reached"] == 1000 * 0.5 * 0.4 * 0.3
    assert r10["monthly_contribution_per_1000_reached"] == round(60 * 4 * 2.0)
    assert pv["optimised"] == "monthly_contribution_per_1000_reached"


def test_readiness_never_says_launch():
    good = {**FULL, "fixed_costs_per_month": 10, "launch_costs": 0, "unit_cost": 2}
    biz = B.business_case(_summary(stated=40, ci=(35, 45)), make_brief(price=10), good)
    assert biz["readiness"]["fails"] == 0
    assert "real-world test" in biz["readiness"]["verdict"] and "not for launch" in biz["readiness"]["verdict"]
    bad = B.business_case(_summary(stated=2, ci=(0, 5)), make_brief(price=10), {**FULL, "unit_cost": 20})
    assert bad["readiness"]["verdict"].startswith("not ready")


def test_rank_scenarios_uses_same_assumptions():
    a, b = make_brief(price=10, scenario_id="S0", scenario_name="10"), make_brief(price=12, scenario_id="S1", scenario_name="12")
    r = B.rank_scenarios([(_summary(stated=20), a), (_summary(stated=19, ci=(14, 24)), b)], FULL)
    assert r["ranked_by"] == "profit_total"
    assert r["ranking"][0] == "S1"  # higher price, almost the same intent
    assert r["clear_winner"] is False  # intervals overlap
    assert sorted(x["rank"] for x in r["rows"]) == [1, 2]


def test_business_rows_validate(people, run):
    brief, v = run
    sm = summarize(people, v, brief, deep=False)
    biz = B.business_case(sm, brief, FULL)
    rows = [S.AnalysisResult.model_validate(x) for x in business_results("r", "S0", biz, sm["n"])]
    assert all(r.status == "assumption" for r in rows)
    with pytest.raises(Exception):
        S.AnalysisResult.model_validate({**business_results("r", "S0", biz, 1)[0], "unit": "usd"})


def test_scenario_engine_returns_a_business_ranking(people):
    import asyncio
    from services.simulation.scenarios.engine import build_briefs, run_scenarios
    from services.simulation.tests.test_scenarios import BASE, CTX
    briefs = build_briefs(BASE, [{"name": "Base"}, {"name": "12 EGP", "offer": {"price": 12}, "types": ["price_change"]}], CTX)
    res = asyncio.run(run_scenarios(people[:40], briefs, rounds=1, repeats=1, assumptions={"unit_cost": 5}))
    biz = res["business"]
    assert biz["ranked_by"] == "contribution_total"  # fixed costs not given: profit is missing, contribution is not
    assert len(biz["cases"]) == 2 and biz["cases"][0]["assumptions"]["unit_cost"]["source"] == "user"
