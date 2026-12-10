"""Validation metrics (task M2-10; blueprint 7.8)."""
import math

import pytest

from services.trust import metrics as m


def test_mean_absolute_error_and_bias():
    pairs = [(0.5, 0.4), (0.2, 0.3)]
    assert m.mean_absolute_error(pairs) == pytest.approx(0.1)
    assert m.bias(pairs) == pytest.approx(0.0), "overshoot and undershoot cancel in the signed error"
    assert m.bias([(0.6, 0.4), (0.5, 0.4)]) == pytest.approx(0.15)
    assert m.rmse([(0.5, 0.4)]) == pytest.approx(0.1)


def test_brier_score_rewards_a_confident_correct_prediction():
    assert m.brier_score([1.0, 0.0], [True, False]) == 0.0
    assert m.brier_score([0.5, 0.5], [True, False]) == pytest.approx(0.25)
    assert m.brier_score([0.0], [True]) == 1.0


def test_log_loss_punishes_a_confident_wrong_prediction():
    assert m.log_loss([0.9], [True]) < m.log_loss([0.6], [True])
    assert m.log_loss([0.000001], [True]) > 10


def test_total_variation_distance_on_a_categorical_question():
    assert m.total_variation_distance({"a": 0.5, "b": 0.5}, {"a": 0.5, "b": 0.5}) == 0.0
    assert m.total_variation_distance({"a": 1.0}, {"b": 1.0}) == pytest.approx(1.0)


def test_calibration_curve_and_error():
    probs = [0.1] * 10 + [0.9] * 10
    outcomes = [False] * 9 + [True] + [True] * 9 + [False]
    rows = m.calibration_curve(probs, outcomes, bins=5)
    assert sum(r["n"] for r in rows) == 20
    assert rows[0]["mean_predicted"] == pytest.approx(0.1)
    assert rows[0]["observed_rate"] == pytest.approx(0.1)
    assert m.expected_calibration_error(probs, outcomes, bins=5) == pytest.approx(0.0, abs=0.01)
    bad = m.expected_calibration_error([0.9] * 10, [False] * 10, bins=5)
    assert bad == pytest.approx(0.9, abs=0.01)


def test_subgroup_error_gap_finds_the_worst_served_group():
    g = m.subgroup_error_gap({"women": 0.02, "men": 0.12, "rural": 0.05})
    assert g["worst"]["group"] == "men" and g["best"]["group"] == "women"
    assert g["gap"] == pytest.approx(0.10)
    assert m.subgroup_error_gap({})["gap"] is None


def test_diversity_detects_response_collapse():
    assert m.diversity([True] * 100)["collapsed"] is True
    mixed = m.diversity([True] * 60 + [False] * 40)
    assert mixed["collapsed"] is False and mixed["distinct"] == 2
    assert mixed["normalised_entropy"] > 0.9
    assert m.diversity([])["n"] == 0


def test_repeat_run_stability_reports_the_spread():
    s = m.repeat_run_stability([0.50, 0.52, 0.48])
    assert s["runs"] == 3 and s["mean"] == pytest.approx(0.50)
    assert s["range"] == pytest.approx(0.04)
    assert m.repeat_run_stability([0.5, 0.5])["sd"] == 0.0


def test_metric_selection_matches_the_benchmark_design():
    """Blueprint 7.8: do not compute a metric merely because it is familiar."""
    aggregate = {"key": "x", "subgroups": []}
    assert "log_loss" not in m.choose_metrics(aggregate), \
        "there are no real per-person outcomes to score a log loss against"
    assert "internal_brier_score" in m.choose_metrics(aggregate)
    with_sub = {"key": "x", "subgroups": [{"group": "gender", "level": "female", "observed": 0.6}]}
    assert "subgroup_error_gap" in m.choose_metrics(with_sub)
    micro = {"key": "x", "subgroups": [], "respondent_level": True}
    assert {"log_loss", "brier_score", "calibration_curve"} <= set(m.choose_metrics(micro))
