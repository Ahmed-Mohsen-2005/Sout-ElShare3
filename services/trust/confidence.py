"""Confidence rubric v2 (task M2-11; blueprint 7.8 "Confidence labels").

Blueprint 7.8: "These labels need a documented scoring rubric. They must not be arbitrary visual
decoration." So nothing here is hard-coded. A label is the output of counted checks, every check
reports the reason it passed or failed, and the reasons are what the UI and the report show.

What changed from v1: the rubric now has benchmark evidence to stand on (M2-09, M2-10). A result
is scored on its own precision *and* on how well the model does on the hold-out questions, on
whether the audience has enough evidence behind it, and on which sampling method drew it.

The ceiling is real. "Higher evidence" needs a benchmark the model actually passes most of and a
sample drawn from licensed microdata. Neither is true today, so today the ceiling is "moderate",
and the rubric says so rather than flattering the product.

Computed at four levels: a scenario result, a benchmark question, a segment, and a recommendation.
"""
from __future__ import annotations

RUBRIC_VERSION = "v2"

LABELS = ("higher", "moderate", "low")

# Thresholds, all in one place so the documentation and the code cannot drift apart.
T = {
    "min_agents": 100,
    "max_repeat_sd_points": 5.0,
    "max_ci_width_points": 20.0,
    "good_benchmark_mae": 0.10,
    "higher_benchmark_mae": 0.05,
    "higher_within_tolerance_share": 0.60,
    "min_scored_questions": 10,
    "min_segment_n": 30,
    "max_subgroup_gap": 0.10,
    "max_question_error": 0.10,
}


def _check(ok: bool, good: str, bad: str) -> dict:
    return {"ok": bool(ok), "reason": ("+ " + good) if ok else ("- " + bad)}


def _label(points: int, total: int, cap: str) -> str:
    share = points / total if total else 0.0
    label = "higher" if share >= 0.85 else "moderate" if share >= 0.55 else "low"
    return label if LABELS.index(label) >= LABELS.index(cap) else cap


def ceiling(evaluation: dict | None, sampling_method: str = "calibrated_aggregate") -> dict:
    """The best label any result may carry right now, and why."""
    reasons = []
    cap = "higher"
    if not evaluation or not evaluation.get("questions_scored"):
        return {"cap": "low", "reasons": ["no hold-out benchmark has been run, so nothing is validated"]}
    h = evaluation["headline"]
    if evaluation["questions_scored"] < T["min_scored_questions"]:
        cap = "low"
        reasons.append(f"only {evaluation['questions_scored']} hold-out questions can be scored "
                       f"(the rubric needs {T['min_scored_questions']})")
    if (h["mean_absolute_error"] or 1.0) > T["higher_benchmark_mae"] or \
       (h["within_tolerance_share"] or 0.0) < T["higher_within_tolerance_share"]:
        cap = "moderate" if cap != "low" else cap
        reasons.append(
            f"benchmark MAE is {h['mean_absolute_error']:.1%} and {h['within_tolerance']} of "
            f"{evaluation['questions_scored']} questions land inside the survey's own margin of error; "
            f"'higher' needs MAE under {T['higher_benchmark_mae']:.0%} and "
            f"{T['higher_within_tolerance_share']:.0%} inside it")
    if sampling_method != "microdata":
        cap = "moderate" if cap != "low" else cap
        reasons.append("the sample comes from the calibrated-aggregate fallback, not licensed microdata")
    if not reasons:
        reasons.append("benchmark and sampling method both support the top label")
    return {"cap": cap, "reasons": reasons}


# --------------------------------------------------------------------------- scenario level
def for_scenario(summary: dict, stability: dict, n: int, category_status: str, engine: str,
                 message_untested: bool, evaluation: dict | None = None,
                 sampling_method: str = "calibrated_aggregate",
                 audience_warnings: list | None = None) -> dict:
    """Confidence for one scenario's headline result. Replaces the v1 rubric in analysis.py."""
    ci = summary.get("interested_ci", [0, 100])
    h = (evaluation or {}).get("headline", {})
    warn = {w.get("code") for w in (audience_warnings or [])}
    checks = [
        ("sample_size", _check(n >= T["min_agents"], f"{n} agents",
                               f"only {n} agents, so sampling noise is large")),
        ("repeat_stability", _check(stability["sd"] <= T["max_repeat_sd_points"],
                                    f"stable across {stability['runs']} runs (SD {stability['sd']} pts)",
                                    f"varies across {stability['runs']} runs (SD {stability['sd']} pts)")),
        ("category_data", _check(category_status == "published", "budget share from published data",
                                 "budget share is an assumption, not data")),
        ("no_herding", _check(not summary.get("herding", {}).get("flag"), "no herding collapse",
                              "opinions collapsed toward each other (herding flag)")),
        ("precision", _check(ci[1] - ci[0] < T["max_ci_width_points"],
                             f"95% interval {ci[0]}-{ci[1]}%",
                             f"wide 95% interval {ci[0]}-{ci[1]}%")),
        ("benchmark_coverage", _check(
            (evaluation or {}).get("questions_scored", 0) >= T["min_scored_questions"],
            f"{(evaluation or {}).get('questions_scored', 0)} hold-out questions scored",
            "the hold-out benchmark covers too few questions to lean on")),
        ("benchmark_accuracy", _check(
            (h.get("mean_absolute_error") or 1.0) <= T["good_benchmark_mae"],
            f"model is within {h.get('mean_absolute_error', 0):.1%} of published survey answers on average",
            f"model is {h.get('mean_absolute_error', 1):.1%} off published survey answers on average")),
        ("audience_coverage", _check(
            not ({"thin_frame", "rare_audience"} & warn),
            "the audience has enough evidence behind it",
            "the audience is a thin slice of the population, so its numbers are indicative only")),
    ]
    points = sum(c["ok"] for _, c in checks)
    # Either the caller knows the wording was not tested, or the summary says the creative
    # assessment did not run (the scenario engine sets message_assessed).
    if message_untested or summary.get("message_assessed") is False:
        points -= 2
        checks.append(("message_untested", {"ok": False,
                       "reason": "- the ad message is not scored by the behaviour model: the rules "
                                 "engine does not read ad messages and LLM agents only word the "
                                 "reactions, so results ignore the wording until a creative "
                                 "assessment runs"}))
    cap = ceiling(evaluation, sampling_method)
    label = _label(max(points, 0), 8, cap["cap"])
    return {
        "label": label, "points": points, "of": 8, "rubric": RUBRIC_VERSION,
        "checks": {k: v for k, v in checks},
        "reasons": [v["reason"] for _, v in checks] + [f"- ceiling: {r}" for r in cap["reasons"]],
        "ceiling": cap,
        "level": "scenario",
    }


# --------------------------------------------------------------------------- question level
def for_question(question_key: str, evaluation: dict) -> dict:
    """Confidence in one modelled attitude, from its own hold-out error (M2-11)."""
    row = next((q for q in evaluation["questions"] if q["key"] == question_key), None)
    if row is None:
        return {"label": "low", "rubric": RUBRIC_VERSION, "level": "question",
                "reasons": [f"- {question_key} is not in the benchmark suite"]}
    if not row["scored"]:
        return {"label": "low", "rubric": RUBRIC_VERSION, "level": "question",
                "reasons": [f"- not modelled: {row['reason']}"]}
    stab = evaluation["stability"]["by_question"].get(question_key, {})
    checks = [
        ("within_tolerance", _check(row["within_tolerance"],
                                    "inside the survey's own margin of error",
                                    f"{row['absolute_error']:.1%} away from the published figure")),
        ("error_size", _check(row["absolute_error"] <= T["max_question_error"],
                              f"error {row['absolute_error']:.1%}",
                              f"large error {row['absolute_error']:.1%}")),
        ("anchored", _check(row.get("intercept_kind") == "anchored",
                            "predicted forward from a published figure",
                            "rests on a structural prior with no published anchor")),
        ("stable", _check((stab.get("sd") or 1.0) <= 0.03,
                          f"stable across repeated populations (SD {stab.get('sd')})",
                          f"moves across repeated populations (SD {stab.get('sd')})")),
        ("not_collapsed", _check(not row["diversity"]["collapsed"],
                                 "agents disagree with each other",
                                 "almost every agent gives the same answer (response collapse)")),
    ]
    points = sum(c["ok"] for _, c in checks)
    cap = ceiling(evaluation, evaluation["versions"].get("sampling_method", "calibrated_aggregate"))
    return {"label": _label(points, 5, cap["cap"]), "points": points, "of": 5,
            "rubric": RUBRIC_VERSION, "level": "question", "question": question_key,
            "checks": dict(checks), "reasons": [v["reason"] for _, v in checks], "ceiling": cap}


# --------------------------------------------------------------------------- segment level
def for_segment(segment_name: str, n: int, evaluation: dict | None = None,
                subgroup_gap: float | None = None) -> dict:
    """Confidence in a segment finding (M2-11: per question, segment and recommendation)."""
    ev_gap = subgroup_gap
    if ev_gap is None and evaluation:
        ev_gap = ((evaluation.get("subgroups") or {}).get("error_gap") or {}).get("gap")
    checks = [
        ("segment_size", _check(n >= T["min_segment_n"], f"{n} agents in this segment",
                                f"only {n} agents in this segment")),
        ("subgroup_validation", _check(
            ev_gap is not None and ev_gap <= T["max_subgroup_gap"],
            f"subgroup error gap on the benchmark is {ev_gap:.1%}" if ev_gap is not None else "",
            f"subgroup error gap is {ev_gap:.1%}" if ev_gap is not None
            else "no subgroup validation exists for this breakdown")),
        ("benchmark_exists", _check(bool(evaluation and evaluation.get("questions_scored")),
                                    "a hold-out benchmark has been run",
                                    "no hold-out benchmark has been run")),
    ]
    points = sum(c["ok"] for _, c in checks)
    cap = ceiling(evaluation, (evaluation or {}).get("versions", {}).get("sampling_method", "calibrated_aggregate"))
    return {"label": _label(points, 3, cap["cap"]), "points": points, "of": 3,
            "rubric": RUBRIC_VERSION, "level": "segment", "segment": segment_name, "n": n,
            "checks": dict(checks), "reasons": [v["reason"] for _, v in checks], "ceiling": cap}


# --------------------------------------------------------------------------- recommendation level
def for_recommendation(parts: list) -> dict:
    """A recommendation is only as strong as the weakest thing it rests on."""
    if not parts:
        return {"label": "low", "rubric": RUBRIC_VERSION, "level": "recommendation",
                "reasons": ["- this recommendation names no evidence"]}
    worst = max(parts, key=lambda p: LABELS.index(p["label"]))
    return {
        "label": worst["label"], "rubric": RUBRIC_VERSION, "level": "recommendation",
        "rests_on": [{"level": p.get("level"), "name": p.get("question") or p.get("segment") or "scenario",
                      "label": p["label"]} for p in parts],
        "reasons": [f"- weakest link: {worst.get('question') or worst.get('segment') or 'scenario result'} "
                    f"({worst['label']})"] + worst.get("reasons", [])[:3],
    }


def rubric_card() -> dict:
    """What the Trust Center prints to explain a label (blueprint 8.11 'confidence explanation')."""
    return {
        "version": RUBRIC_VERSION,
        "labels": list(LABELS),
        "thresholds": T,
        "levels": {
            "scenario": ["sample_size", "repeat_stability", "category_data", "no_herding", "precision",
                         "benchmark_coverage", "benchmark_accuracy", "audience_coverage"],
            "question": ["within_tolerance", "error_size", "anchored", "stable", "not_collapsed"],
            "segment": ["segment_size", "subgroup_validation", "benchmark_exists"],
            "recommendation": ["the weakest label among everything it rests on"],
        },
        "scoring": "a label is the share of checks passed: 85% or more is higher, 55% or more is "
                   "moderate, below that is low; a ceiling can lower it but never raise it",
        "ceiling_rule": "'higher' requires a hold-out MAE under 5%, 60% of questions inside the "
                        "survey's margin of error, and a sample drawn from licensed microdata",
        "never": "labels are never set by hand and never chosen for presentation",
    }
