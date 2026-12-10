"""Task M3-14: fitting response curves to experimental data.

The data below is SYNTHETIC test data drawn from a known curve, so the fit can be checked against the truth.
It is not pilot data and is never shipped as such.
"""
import math

import pytest

from services.analytics import calibration as C
from services.simulation.rng import stream

A, B = 2.0, -0.25  # true curve: 50% at price 8


def synthetic(prices, n, seed=1, split="train"):
    rng = stream(seed, "synthetic-pilot")
    rows = []
    for x in prices:
        p = 1 / (1 + math.exp(-(A + B * x)))
        rows.append({"price": x, "offered": n, "bought": sum(rng.random() < p for _ in range(n)), "split": split,
                     "source": "synthetic test fixture", "method": "simulated draw from a known curve"})
    return rows


def test_no_data_stays_uncalibrated():
    c = C.calibrate([])
    assert c["calibration_status"] == "uncalibrated" and "M2-18" in c["reason"]
    assert C.calibrated_curve(c, [5, 10]) is None


def test_mle_recovers_the_true_curve():
    fit = C.fit_logistic(synthetic([2, 4, 6, 8, 10, 12, 14], 2000))
    assert abs(fit["a"] - A) < 3 * fit["se_a"] and abs(fit["b"] - B) < 3 * fit["se_b"]
    assert fit["b_ci"][0] < B < fit["b_ci"][1]
    lo, hi = fit["price_at_50pct_ci"]
    assert lo < 8 < hi
    assert fit["deviance"] >= 0 and fit["df"] == 5


def test_standard_errors_shrink_with_more_people():
    small = C.fit_logistic(synthetic([2, 6, 10, 14], 100))
    big = C.fit_logistic(synthetic([2, 6, 10, 14], 1600))
    assert big["se_b"] < small["se_b"] / 2.5  # ~ 1/sqrt(16) = 1/4


def test_mle_matches_closed_form_for_two_prices():
    rows = [{"price": 0, "offered": 100, "bought": 80, "source": "s", "method": "m"},
            {"price": 10, "offered": 100, "bought": 20, "source": "s", "method": "m"}]
    fit = C.fit_logistic(rows)  # saturated: the curve passes through both points
    assert abs(fit["a"] - math.log(4)) < 1e-6 and abs(fit["b"] - (-2 * math.log(4) / 10)) < 1e-6
    assert abs(fit["price_at_50pct"] - 5) < 1e-6 and abs(fit["deviance"]) < 1e-6
    p = C.predict(fit, 0)
    assert p["lower"] < 0.8 < p["upper"]


def test_bad_or_unidentified_data_is_refused():
    with pytest.raises(ValueError):
        C.fit_logistic([{"price": 5, "offered": 10, "bought": 3, "source": "s", "method": "m"}])
    with pytest.raises(ValueError):
        C.fit_logistic([{"price": 5, "offered": 10, "bought": 0, "source": "s", "method": "m"},
                        {"price": 9, "offered": 10, "bought": 0, "source": "s", "method": "m"}])
    with pytest.raises(ValueError):
        C.calibrate([{"price": 5, "offered": 10, "bought": 11, "source": "s", "method": "m"}])
    with pytest.raises(ValueError):  # provenance is required
        C.calibrate([{"price": 5, "offered": 10, "bought": 3}])


def test_test_split_never_enters_the_fit():
    train = synthetic([2, 6, 10, 14], 500, seed=2)
    test = synthetic([4, 8, 12], 500, seed=3, split="test")
    poisoned = [{**r, "bought": 0} for r in test]  # if test rows were fitted, the curve would move
    a = C.calibrate(train + test)
    b = C.calibrate(train + poisoned)
    assert a["curve"]["a"] == b["curve"]["a"] and a["curve"]["b"] == b["curve"]["b"]
    assert a["test"]["mae_pts"] < b["test"]["mae_pts"]
    assert a["calibration_status"] == "calibrated" and a["sources"] == ["synthetic test fixture"]
    assert "warning" in C.calibrate(train) and C.calibrate(train)["test"] is None


def test_conversion_ratio_interval_covers_the_true_rate():
    """The simulation states intent at 1.25x the true purchase rate (true conversion 0.8). A 95% interval
    should cover 0.8 in most of 20 independent synthetic pilots, and the estimates should centre on it."""
    hits, rates = 0, []
    for seed in range(20):
        rows = synthetic([6, 10, 14], 400, seed=100 + seed)
        sim = {r["price"]: 1.25 / (1 + math.exp(-(A + B * r["price"]))) for r in rows}
        c = C.conversion_ratio(rows, sim, reps=200, seed=seed)
        hits += c["ci"][0] <= 0.8 <= c["ci"][1]
        rates.append(c["rate"])
    assert hits >= 16
    assert abs(sum(rates) / len(rates) - 0.8) < 0.02


def test_calibrated_curve_has_intervals():
    c = C.calibrate(synthetic([2, 6, 10, 14], 800, seed=5))
    curve = C.calibrated_curve(c, [4, 8, 12])
    assert [x["price"] for x in curve] == [4, 8, 12]
    assert all(x["lower"] <= x["p"] <= x["upper"] for x in curve)
    assert curve[0]["p"] > curve[-1]["p"]


def test_price_panel_reports_calibration(people, run):
    from services.analytics.pricing import price_response
    brief, v = run
    final = v["rounds"][-1]
    plain = price_response(people, final, brief)
    assert plain["calibration"]["calibration_status"] == "uncalibrated" and "calibrated_curve" not in plain
    pilot = synthetic([0, 5, 10, 15, 20], 300, seed=9) + synthetic([10], 300, seed=10, split="test")
    cal = price_response(people, final, {**brief, "pilot_data": pilot})
    assert cal["calibration"]["calibration_status"] == "calibrated"
    assert len(cal["calibrated_curve"]) == len(cal["curve"])
    assert cal["wtp"]["calibration_status"] == "uncalibrated"  # agent WTP itself is still the model's
