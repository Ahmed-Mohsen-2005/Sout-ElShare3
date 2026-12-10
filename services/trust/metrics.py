"""Validation metrics (task M2-10; blueprint 7.8 "candidate metrics").

Pure functions, no dependencies beyond the standard library, so CI runs them anywhere.

Blueprint 7.8 is explicit: "Metric selection must match the data type and benchmark design. Do not
calculate a metric merely because it is familiar." Each function below says what it is for and
what it needs, and `choose_metrics` picks the set a question's type actually supports.
"""
from __future__ import annotations

import math
from collections import Counter


def mean_absolute_error(pairs) -> float:
    """MAE between predicted and observed shares. For proportions compared one to one."""
    pairs = list(pairs)
    return sum(abs(p - o) for p, o in pairs) / len(pairs) if pairs else float("nan")


def bias(pairs) -> float:
    """Signed mean error: positive means the model predicts higher than observed."""
    pairs = list(pairs)
    return sum(p - o for p, o in pairs) / len(pairs) if pairs else float("nan")


def rmse(pairs) -> float:
    pairs = list(pairs)
    return math.sqrt(sum((p - o) ** 2 for p, o in pairs) / len(pairs)) if pairs else float("nan")


def brier_score(probabilities, outcomes) -> float:
    """Brier score for probabilistic binary predictions. Lower is better; 0.25 is a coin flip."""
    probabilities, outcomes = list(probabilities), list(outcomes)
    if not probabilities:
        return float("nan")
    return sum((p - (1.0 if y else 0.0)) ** 2 for p, y in zip(probabilities, outcomes)) / len(probabilities)


def log_loss(probabilities, outcomes, eps: float = 1e-9) -> float:
    """Log loss for probabilistic predictions. Needs per-case outcomes, not aggregates."""
    probabilities, outcomes = list(probabilities), list(outcomes)
    if not probabilities:
        return float("nan")
    total = 0.0
    for p, y in zip(probabilities, outcomes):
        p = min(max(p, eps), 1 - eps)
        total += -(math.log(p) if y else math.log(1 - p))
    return total / len(probabilities)


def total_variation_distance(predicted: dict, observed: dict) -> float:
    """Distribution distance for a categorical question. 0 = identical, 1 = disjoint."""
    keys = set(predicted) | set(observed)
    return 0.5 * sum(abs(predicted.get(k, 0.0) - observed.get(k, 0.0)) for k in keys)


def calibration_curve(probabilities, outcomes, bins: int = 5) -> list:
    """Predicted probability against the realised rate, in bins. The honest picture of calibration."""
    rows = [{"bin": i, "range": [round(i / bins, 2), round((i + 1) / bins, 2)],
             "n": 0, "mean_predicted": 0.0, "observed_rate": 0.0} for i in range(bins)]
    acc = [[0.0, 0] for _ in range(bins)]
    for p, y in zip(probabilities, outcomes):
        i = min(bins - 1, int(p * bins))
        rows[i]["n"] += 1
        acc[i][0] += p
        acc[i][1] += 1 if y else 0
    for i, r in enumerate(rows):
        if r["n"]:
            r["mean_predicted"] = round(acc[i][0] / r["n"], 4)
            r["observed_rate"] = round(acc[i][1] / r["n"], 4)
    return rows


def expected_calibration_error(probabilities, outcomes, bins: int = 5) -> float:
    rows = calibration_curve(probabilities, outcomes, bins)
    n = sum(r["n"] for r in rows) or 1
    return round(sum(r["n"] / n * abs(r["mean_predicted"] - r["observed_rate"]) for r in rows if r["n"]), 4)


def subgroup_error_gap(errors_by_group: dict) -> dict:
    """Worst and best subgroup error, and the gap between them (blueprint 7.8 'subgroup error gaps')."""
    if not errors_by_group:
        return {"gap": None, "worst": None, "best": None}
    worst = max(errors_by_group.items(), key=lambda kv: kv[1])
    best = min(errors_by_group.items(), key=lambda kv: kv[1])
    return {"gap": round(worst[1] - best[1], 4), "worst": {"group": worst[0], "error": round(worst[1], 4)},
            "best": {"group": best[0], "error": round(best[1], 4)}}


def diversity(values) -> dict:
    """Response diversity and collapse check (blueprint 7.8).

    `collapsed` is True when almost every agent gives the same answer, which is the failure mode
    an LLM panel falls into and the thing a simulated panel must be checked for.
    """
    values = list(values)
    if not values:
        return {"n": 0, "distinct": 0, "top_share": 0.0, "entropy": 0.0, "collapsed": False}
    counts = Counter(values)
    n = len(values)
    top = counts.most_common(1)[0][1] / n
    ent = -sum((c / n) * math.log(c / n) for c in counts.values())
    max_ent = math.log(len(counts)) if len(counts) > 1 else 0.0
    return {"n": n, "distinct": len(counts), "top_share": round(top, 4),
            "entropy": round(ent, 4), "normalised_entropy": round(ent / max_ent, 4) if max_ent else 0.0,
            "collapsed": top >= 0.95}


def repeat_run_stability(values) -> dict:
    """Spread of a headline across repeated runs (blueprint 7.8 'repeat-run stability')."""
    values = list(values)
    if not values:
        return {"runs": 0, "mean": None, "sd": None, "min": None, "max": None}
    m = sum(values) / len(values)
    sd = math.sqrt(sum((v - m) ** 2 for v in values) / len(values))
    return {"runs": len(values), "values": [round(v, 4) for v in values], "mean": round(m, 4),
            "sd": round(sd, 4), "min": round(min(values), 4), "max": round(max(values), 4),
            "range": round(max(values) - min(values), 4)}


def choose_metrics(question: dict) -> list:
    """Which metrics this question's type and data actually support (blueprint 7.8).

    An aggregate-only benchmark (a published national percentage, no respondent-level data)
    supports an error on the share and the simulated panel's own calibration and diversity. It
    does **not** support log loss or a Brier score against real outcomes, because we have no real
    per-respondent outcomes to score against. Saying so is part of the result.
    """
    metrics = ["absolute_error", "within_tolerance", "diversity"]
    if question.get("subgroups"):
        metrics.append("subgroup_error_gap")
    if question.get("respondent_level"):
        metrics += ["brier_score", "log_loss", "calibration_curve"]
    else:
        metrics.append("internal_brier_score")
    return metrics
