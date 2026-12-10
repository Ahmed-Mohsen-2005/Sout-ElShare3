"""Task M3-12: Parallel Egypt / alternate futures."""
import asyncio

import pytest

from services.simulation.scenarios.futures import FUTURES, LABEL, future_scenarios, run_futures
from services.simulation.tests.test_scenarios import BASE, CTX


@pytest.fixture(scope="module")
def futures(people):
    return asyncio.run(run_futures(people, BASE, CTX, rounds=2, repeats=2))


def test_every_blueprint_future_is_available():
    assert set(FUTURES) == {"higher_price_pressure", "lower_purchasing_power", "competitor_promotion", "better_delivery",
                            "positioning"}
    specs = future_scenarios(BASE)
    assert specs[0]["name"].startswith("Baseline") and not specs[0].get("hypothetical")
    assert all(s["hypothetical"] and LABEL in s["assumptions"] for s in specs[1:])


def test_futures_are_labelled_and_record_changes(futures):
    rows = futures["futures"]
    assert len(rows) == 6 and rows[0]["future"] == "baseline"
    for r in rows[1:]:
        assert r["label"] == LABEL and r["status"] == "assumption"
        assert r["changed_variables"] and r["changed_assumptions"]
    assert "not forecasts" in futures["disclaimer"]
    assert "same in every future" in futures["observed_data"]["note"]


def test_futures_move_in_the_expected_direction(futures):
    by = {r["future"]: r for r in futures["futures"]}
    base = by["baseline"]["stated_intent_pct"]
    assert by["lower_purchasing_power"]["stated_intent_pct"] <= base
    assert by["higher_price_pressure"]["stated_intent_pct"] <= base
    assert by["competitor_promotion"]["stated_intent_pct"] <= base
    assert by["better_delivery"]["stated_intent_pct"] >= base


def test_sensitivity_to_the_size_of_the_change(futures):
    by = {r["future"]: r for r in futures["futures"]}
    s = by["lower_purchasing_power"]["sensitivity"]
    mags = [p["magnitude"] for p in s["points"]]
    assert mags == [7.5, 15, 22.5]
    vals = [p["stated_intent_pct"] for p in s["points"]]
    assert vals[0] >= vals[1] >= vals[2]  # a deeper income fall never raises stated intent
    assert "sensitivity" not in by["positioning"]  # categorical: no magnitude


def test_same_population_and_seed(futures, people):
    assert futures["versions"]["seed"] == 7
    again = asyncio.run(run_futures(people, BASE, CTX, futures=["lower_purchasing_power"], rounds=2, repeats=2, sensitivity=False))
    assert again["futures"][1]["stated_intent_pct"] == {r["future"]: r for r in futures["futures"]}["lower_purchasing_power"]["stated_intent_pct"]


def test_invalid_futures_are_rejected():
    with pytest.raises(ValueError):
        future_scenarios(BASE, ["meteor"])
    with pytest.raises(ValueError):
        future_scenarios(BASE, ["positioning"], {"positioning": "luxury-space"})


def test_income_shock_raises_price_pain_only_when_set(people):
    from services.simulation.behavior.model import DEFAULT, _price_parts, offer_terms, traits
    from services.simulation.tests.conftest import make_brief
    p = people[0]
    t = traits(p)
    base = make_brief()
    shock = make_brief(income_shock_pct=-30)
    a = _price_parts(p, base, 10, offer_terms(base), t, DEFAULT)["price"]
    b = _price_parts(p, shock, 10, offer_terms(shock), t, DEFAULT)["price"]
    assert abs(b / a - (1 / 0.7) ** DEFAULT.income_price_elasticity) < 1e-9
    assert _price_parts(p, base, 10, offer_terms(base), t, DEFAULT)["price"] == t["price_sensitivity"] * DEFAULT.pain_price * 10 / 10
