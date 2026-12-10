"""Benchmark hold-out suite (task M2-09; blueprint 7.8).

The suite is a set of published Arab Barometer Wave IX (Egypt) questions that persona
construction has never seen. It is data, not code: `data/processed/benchmarks/*.json`.

Two rules make the suite worth anything, and both are enforced here:

  1. **The split is real.** A question is a hold-out only if its source is registered with
     `used_for: [benchmark_holdout]` and is not used for persona construction. Items that *are*
     used in construction are listed in the file under `excluded_because_used_in_construction`.
  2. **No tuning.** Model coefficients are fixed before scoring. Nothing in this package writes
     back to the model.

A question with `modelled: false` stays in the suite on purpose: the honest number is "we cannot
answer 11 of these 24", and the Trust Center shows it.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from services.population import registry

ROOT = Path(__file__).resolve().parents[2]
BENCHMARK_DIR = ROOT / "data" / "processed" / "benchmarks"
DEFAULT_SUITE = "ab9_egypt_holdout"

MIN_HOLDOUT_QUESTIONS = 20      # blueprint 7.8 asks for 20-30
MIN_SCORABLE_FOR_FINAL = 10     # plan M2-09: at least 10 for the final


class BenchmarkError(ValueError):
    pass


@lru_cache(maxsize=4)
def load(suite: str = DEFAULT_SUITE) -> dict:
    path = BENCHMARK_DIR / f"{suite}.json"
    if not path.is_file():
        raise BenchmarkError(f"No benchmark suite {suite!r} in {BENCHMARK_DIR}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    src = registry.by_id(doc["_source"]["registry_id"])
    if "benchmark_holdout" not in src.get("used_for", []):
        raise BenchmarkError(
            f"{src['id']} is not registered as a benchmark hold-out source; the split would be meaningless")
    if "persona_construction" in src.get("used_for", []):
        raise BenchmarkError(f"{src['id']} is used in persona construction and cannot be a hold-out")
    seen = set()
    for q in doc["questions"]:
        for field in ("key", "question", "response", "observed", "precision", "page", "modelled"):
            if field not in q:
                raise BenchmarkError(f"benchmark question {q.get('key')!r} is missing {field}")
        if q["key"] in seen:
            raise BenchmarkError(f"duplicate benchmark key {q['key']}")
        seen.add(q["key"])
        if not 0.0 <= q["observed"] <= 1.0:
            raise BenchmarkError(f"{q['key']}: observed must be a share between 0 and 1")
        if q["modelled"] and not q.get("attitude_key"):
            raise BenchmarkError(f"{q['key']} is marked modelled but names no attitude key")
        if not q["modelled"] and not q.get("not_modelled_reason"):
            raise BenchmarkError(f"{q['key']} is not modelled and must say why")
    if len(doc["questions"]) < MIN_HOLDOUT_QUESTIONS:
        raise BenchmarkError(
            f"the suite has {len(doc['questions'])} questions; blueprint 7.8 asks for at least {MIN_HOLDOUT_QUESTIONS}")
    return doc


def questions(suite: str = DEFAULT_SUITE) -> list:
    return load(suite)["questions"]


def scorable(suite: str = DEFAULT_SUITE) -> list:
    """Questions the model can actually answer. The rest are reported, not scored."""
    return [q for q in questions(suite) if q["modelled"]]


def unscorable(suite: str = DEFAULT_SUITE) -> list:
    return [q for q in questions(suite) if not q["modelled"]]


def tolerance(q: dict) -> float:
    """How close counts as agreement, in share points.

    The survey's own margin of error is +/-3 points; a figure the report prints as "roughly"
    carries more slack than one it prints exactly.
    """
    moe = load()["_source"]["margin_of_error_points"] / 100
    return moe + (0.03 if q["precision"] == "approximate" else 0.0)


def split_card(suite: str = DEFAULT_SUITE) -> dict:
    """What the Trust Center shows about the benchmark design (blueprint 7.8, 8.11)."""
    doc = load(suite)
    qs = doc["questions"]
    return {
        "benchmark_id": doc["_split"]["benchmark_id"],
        "source": doc["_source"],
        "questions_total": len(qs),
        "questions_scorable": len(scorable(suite)),
        "questions_not_modelled": len(unscorable(suite)),
        "subgroup_rows": sum(len(q.get("subgroups", [])) for q in qs),
        "meets_blueprint_minimum": len(qs) >= MIN_HOLDOUT_QUESTIONS,
        "meets_final_minimum": len(scorable(suite)) >= MIN_SCORABLE_FOR_FINAL,
        "split_rule": doc["_split"]["rule"],
        "tuning_rule": doc["_split"]["tuning_rule"],
        "excluded_because_used_in_construction": doc["_split"]["excluded_because_used_in_construction"],
        "not_modelled": [{"key": q["key"], "question": q["question"], "reason": q["not_modelled_reason"]}
                         for q in unscorable(suite)],
        "precision_legend": doc["_precision"],
    }
