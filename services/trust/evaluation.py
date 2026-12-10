"""Evaluation runner (task M2-10; blueprint 7.8, 17.3).

Runs the hold-out benchmark against a simulated population and stores a ValidationResult with the
model and dataset versions that produced it.

What is compared, and what is not
---------------------------------
We hold published **national percentages**, not respondent-level data. So the comparison is
aggregate against aggregate: the share of simulated agents answering yes against the share of real
Egyptians who did. That supports an absolute error, a tolerance test against the survey's own
margin of error, subgroup error gaps where the report prints a subgroup figure, and diversity and
stability checks on the simulated panel itself.

It does **not** support a Brier score or log loss against real outcomes, because there are no real
per-person outcomes to score against. The runner records that limitation in the result instead of
computing a familiar metric on the wrong data (blueprint 7.8).

Nothing here is invented: a question the model cannot answer is reported as not scored, with the
reason.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

from services.population import attitudes
from services.population.personas import build_population
from services.trust import benchmarks, metrics

ROOT = Path(__file__).resolve().parents[2]
DB = Path(os.environ.get("SES_DB", ROOT / "runs.sqlite"))

EVALUATION_CODE_VERSION = "eval-1"
DEFAULT_N = 400
DEFAULT_REPEATS = 3


def _db():
    c = sqlite3.connect(DB)
    c.execute("""create table if not exists validation_results (
                   id integer primary key, created real, suite text, payload text)""")
    return c


def _share(people, attitude_key: str) -> float:
    return sum(p["attitudes"][attitude_key]["answer"] for p in people) / len(people)


def _probabilities(people, attitude_key: str):
    return [p["attitudes"][attitude_key]["p"] for p in people]


def _answers(people, attitude_key: str):
    return [p["attitudes"][attitude_key]["answer"] for p in people]


SUBGROUP_FILTERS = {
    ("gender", "female"): lambda p: p["gender"] == "female",
    ("gender", "male"): lambda p: p["gender"] == "male",
    ("education", "tertiary"): lambda p: p["education"] == "tertiary",
    ("education", "none"): lambda p: p["education"] == "none",
    ("area", "urban"): lambda p: p["urban"],
    ("area", "rural"): lambda p: not p["urban"],
}


def evaluate_question(people, q: dict) -> dict:
    """Score one benchmark question against one simulated population."""
    row = {"key": q["key"], "question": q["question"], "response": q["response"],
           "observed": q["observed"], "precision": q["precision"], "page": q["page"],
           "metrics_used": metrics.choose_metrics(q)}
    if not q["modelled"]:
        row.update({"scored": False, "reason": q["not_modelled_reason"], "predicted": None})
        return row

    key = q["attitude_key"]
    predicted = _share(people, key)
    tol = benchmarks.tolerance(q)
    err = abs(predicted - q["observed"])
    probs, answers = _probabilities(people, key), _answers(people, key)
    row.update({
        "scored": True,
        "attitude_key": key,
        "predicted": round(predicted, 4),
        "absolute_error": round(err, 4),
        "signed_error": round(predicted - q["observed"], 4),
        "tolerance": round(tol, 4),
        "within_tolerance": err <= tol,
        "internal_brier_score": round(metrics.brier_score(probs, answers), 4),
        "diversity": metrics.diversity(answers),
        "intercept_kind": attitudes._cached_intercepts()[key]["kind"],
        "intercept_method": attitudes._cached_intercepts()[key]["method"],
    })

    subgroups = []
    for sg in q.get("subgroups", []):
        f = SUBGROUP_FILTERS.get((sg["group"], sg["level"]))
        if not f:
            subgroups.append({**sg, "scored": False, "reason": "no filter defined for this subgroup"})
            continue
        rows = [p for p in people if f(p)]
        if len(rows) < 20:
            subgroups.append({**sg, "scored": False, "n": len(rows),
                              "reason": "fewer than 20 agents in this subgroup; too thin to score"})
            continue
        pred = _share(rows, key)
        subgroups.append({**sg, "scored": True, "n": len(rows), "predicted": round(pred, 4),
                          "absolute_error": round(abs(pred - sg["observed"]), 4),
                          "signed_error": round(pred - sg["observed"], 4),
                          # scoring a subgroup is always allowed; presenting the modelled gap as a
                          # finding about that group is not, unless a published gradient backs it
                          "reportable_as_a_group_finding": attitudes.subgroup_reportable(key, sg["group"])})
    row["subgroups"] = subgroups
    scored_sg = {f"{s['group']}:{s['level']}": s["absolute_error"] for s in subgroups if s.get("scored")}
    row["subgroup_error_gap"] = metrics.subgroup_error_gap(scored_sg) if scored_sg else None
    return row


def run(n: int = DEFAULT_N, seed: int = 7, repeats: int = DEFAULT_REPEATS,
        suite: str = benchmarks.DEFAULT_SUITE, store: bool = False) -> dict:
    """Run the whole suite. Returns a ValidationResult."""
    t0 = time.time()
    populations = [build_population(n=n, governorate="egypt", seed=seed + i) for i in range(max(1, repeats))]
    people = populations[0]
    rows = [evaluate_question(people, q) for q in benchmarks.questions(suite)]
    scored = [r for r in rows if r["scored"]]

    pairs = [(r["predicted"], r["observed"]) for r in scored]
    anchored = [r for r in scored if r.get("intercept_kind") == "anchored"]
    prior_only = [r for r in scored if r.get("intercept_kind") == "prior"]

    # repeat-run stability: the same question across independently drawn populations
    stability = {}
    for r in scored:
        values = [_share(pop, r["attitude_key"]) for pop in populations]
        stability[r["key"]] = metrics.repeat_run_stability(values)
    worst_stability = max((v["sd"] for v in stability.values()), default=0.0)

    all_answers = [tuple(p["attitudes"][r["attitude_key"]]["answer"] for r in scored) for p in people]
    collapse = metrics.diversity(all_answers)

    subgroup_rows = [s for r in scored for s in r.get("subgroups", []) if s.get("scored")]
    subgroup_errors = {f"{s['group']}:{s['level']}": s["absolute_error"] for s in subgroup_rows}

    result = {
        "suite": suite,
        "benchmark": benchmarks.split_card(suite),
        "n_agents": n,
        "seed": seed,
        "repeats": len(populations),
        "questions_total": len(rows),
        "questions_scored": len(scored),
        "questions_not_scored": len(rows) - len(scored),
        "headline": {
            "mean_absolute_error": round(metrics.mean_absolute_error(pairs), 4) if pairs else None,
            "rmse": round(metrics.rmse(pairs), 4) if pairs else None,
            "bias": round(metrics.bias(pairs), 4) if pairs else None,
            "within_tolerance": sum(r["within_tolerance"] for r in scored),
            "within_tolerance_share": round(sum(r["within_tolerance"] for r in scored) / len(scored), 4) if scored else None,
            "worst_question": max(scored, key=lambda r: r["absolute_error"])["key"] if scored else None,
            "worst_error": round(max(r["absolute_error"] for r in scored), 4) if scored else None,
            "best_question": min(scored, key=lambda r: r["absolute_error"])["key"] if scored else None,
        },
        "by_intercept_kind": {
            "anchored": {"questions": len(anchored),
                         "mean_absolute_error": round(metrics.mean_absolute_error(
                             [(r["predicted"], r["observed"]) for r in anchored]), 4) if anchored else None,
                         "note": "predicted forward from a published 2022 figure; a genuine out-of-sample test"},
            "prior": {"questions": len(prior_only),
                      "mean_absolute_error": round(metrics.mean_absolute_error(
                          [(r["predicted"], r["observed"]) for r in prior_only]), 4) if prior_only else None,
                      "note": "no published anchor; a structural prior, so a larger error is expected"},
        },
        "subgroups": {
            "rows": subgroup_rows,
            "mean_absolute_error": round(metrics.mean_absolute_error(
                [(s["predicted"], s["observed"]) for s in subgroup_rows]), 4) if subgroup_rows else None,
            "error_gap": metrics.subgroup_error_gap(subgroup_errors) if subgroup_errors else None,
            "limitation": "the published report prints only a few subgroup figures; full subgroup "
                          "validation needs the respondent-level microdata (M2-02)",
        },
        "stability": {"by_question": stability, "worst_sd": round(worst_stability, 4),
                      "method": f"{len(populations)} independently drawn populations, seeds {seed}..{seed + len(populations) - 1}"},
        "diversity": {"answer_pattern": collapse,
                      "method": "distinct answer patterns across the scored questions; collapse means "
                                "almost every agent answers identically"},
        "not_scored": [{"key": r["key"], "question": r["question"], "reason": r["reason"]}
                       for r in rows if not r["scored"]],
        "questions": rows,
        "limitations": [
            "The benchmark holds published national percentages, not respondent-level data, so no "
            "Brier score or log loss against real outcomes can be computed. The Brier score reported "
            "per question is the simulated panel's own, and measures sharpness, not accuracy.",
            "Survey fieldwork was September 2025; the simulation runs later, and part of any error is "
            "time drift rather than model error.",
            "Eleven of the suite's questions are political or service-related items the consumer model "
            "does not attempt. They are listed rather than quietly dropped.",
            "Subgroup validation rests on three printed subgroup figures.",
        ],
        "versions": {
            "attitude_model": attitudes.ATTITUDE_MODEL_VERSION,
            "evaluation_code": EVALUATION_CODE_VERSION,
            "benchmark_id": benchmarks.split_card(suite)["benchmark_id"],
            "persona_schema": "2",
            "sampling_method": "calibrated_aggregate",
            "dataset_versions": {"hiecs": "1", "arab_barometer": "1", "priors": "1"},
        },
        "model_card": attitudes.model_card(),
        "seconds": round(time.time() - t0, 1),
        "label": "These are simulated answers scored against published survey percentages. They "
                 "measure how close the model is, not whether a business decision is right.",
    }
    if store:
        with _db() as c:
            cur = c.execute("insert into validation_results (created, suite, payload) values (?,?,?)",
                            (time.time(), suite, json.dumps(result, ensure_ascii=False)))
            result["validation_result_id"] = cur.lastrowid
    return result


_CACHE = {}


def cached(n: int = DEFAULT_N, seed: int = 7, repeats: int = DEFAULT_REPEATS,
           suite: str = benchmarks.DEFAULT_SUITE) -> dict:
    """The benchmark result other services read.

    A stored result is preferred, so the Trust Center and the confidence rubric show the run that
    was actually recorded. Otherwise the suite is run once per process and kept.
    """
    stored = latest(suite)
    if stored:
        return stored
    key = (n, seed, repeats, suite)
    if key not in _CACHE:
        _CACHE[key] = run(n=n, seed=seed, repeats=repeats, suite=suite)
    return _CACHE[key]


def latest(suite: str = benchmarks.DEFAULT_SUITE) -> dict | None:
    with _db() as c:
        row = c.execute("select id, created, payload from validation_results where suite=? "
                        "order by id desc limit 1", (suite,)).fetchone()
    if not row:
        return None
    out = json.loads(row[2])
    out["validation_result_id"], out["created"] = row[0], row[1]
    return out


def history(limit: int = 20) -> list:
    with _db() as c:
        return [{"id": i, "created": t, "suite": s,
                 "mean_absolute_error": json.loads(p)["headline"]["mean_absolute_error"],
                 "attitude_model": json.loads(p)["versions"]["attitude_model"]}
                for i, t, s, p in c.execute(
                    "select id, created, suite, payload from validation_results order by id desc limit ?", (limit,))]


if __name__ == "__main__":  # pragma: no cover - operator tool
    r = run(n=600, repeats=3)
    h = r["headline"]
    print(f"{r['questions_scored']}/{r['questions_total']} scored   MAE {h['mean_absolute_error']:.3f}   "
          f"bias {h['bias']:+.3f}   within tolerance {h['within_tolerance']}/{r['questions_scored']}")
    for q in sorted([x for x in r["questions"] if x["scored"]], key=lambda x: -x["absolute_error"]):
        mark = "ok " if q["within_tolerance"] else "   "
        print(f"  {mark}{q['key']:32} predicted {q['predicted']:.2f}  observed {q['observed']:.2f}  "
              f"error {q['absolute_error']:.3f}  [{q['intercept_kind']}]")
