"""Sensitivity tests (task M2-15; blueprint 7.8, 17.3).

A result that moves when nothing that matters changed is not a result. This module measures how
far the headline number moves under changes that should not change the answer, and says plainly
when a test could not be run rather than reporting a reassuring zero.

Three families
--------------
sampling      Same brief, same audience, a different draw of agents: new seeds, different sample
              sizes, and calibrated sample selection on and off. If the recommendation flips
              between two draws of the same population, the study was never decided by the
              evidence.

prompt        Same offer, different wording: the free text a user writes (the advertised message
              and the notes) rephrased, reordered or dropped. On the LLM engine this is a real
              measurement. On the rules engine free text never enters the model, so the test is
              reported as not applicable rather than as a perfect score.

attitudes     The modelled attitude shares under resampling. The study headline cannot cover
              these: the simulation reads a persona's circumstances, not its modelled attitudes.
              They are reported to users in their own right, so they are tested in their own
              right, on the benchmark items.

Reading the numbers
-------------------
`spread` is max minus min of the headline across the runs in a family, in percentage points of
stated intent. `flips` counts the runs whose recommended scenario differs from the reference run's.
A flip is the finding that matters: it says the choice between the scenarios is inside the noise.
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import time
from pathlib import Path

from services.analytics.analysis import summarize
from services.population.data_sources import CATS
from services.population.personas import build_population
from services.simulation.simulate import llm_available, run_variant

ROOT = Path(__file__).resolve().parents[2]
DB = Path(os.environ.get("SES_DB", ROOT / "runs.sqlite"))

SENSITIVITY_CODE_VERSION = "sensitivity-1"

# Thresholds. They are a judgement, stated here once so the dashboard and the docs cannot drift
# apart, and they are deliberately not tuned to make our own result look stable.
TOLERANCE_PP = 5.0          # a headline spread wider than this is reported as unstable
FLIP_IS_FATAL = True        # any recommendation flip makes the family unstable whatever the spread

DEFAULT_N = 200
DEFAULT_SEEDS = (7, 23, 101, 404)
DEFAULT_SIZES = (50, 100, 200, 400)
# The per-size precision figure is itself an estimate: three draws would give a noisy
# spread, so it is measured over eight independent draws and reported with its SD.
NOISE_SEEDS = (7, 23, 101, 404, 555, 909, 1313, 2024)


def _db():
    c = sqlite3.connect(DB)
    c.execute("""create table if not exists sensitivity_results (
                   id integer primary key, created real, payload text)""")
    return c


# --------------------------------------------------------------------------- the reference study
def reference_scenarios() -> list:
    """Two scenarios that differ only in price: the smallest study that can have a recommendation."""
    return [{"name": "Baseline: 10 EGP fee", "price": 10.0},
            {"name": "Lower fee: 5 EGP", "price": 5.0}]


def briefs(scenarios=None, category="food", message="", notes="") -> list:
    """Build study briefs without going through the API, so this module has no HTTP dependency."""
    scenarios = scenarios or reference_scenarios()
    scale = max([s["price"] for s in scenarios] + [1.0])
    out = []
    for i, s in enumerate(scenarios):
        out.append({
            "product": "توصيل طلبات السوبر ماركت", "category": category,
            "category_label": CATS[category]["label"], "city": "الدقهلية", "unit": "per_purchase",
            "purchases_per_month": 4, "channel": "app", "reference_price": 15.0, "notes": notes,
            "price_scale": scale, "conversion_rate": 0.5, "seed": 11,
            "scenario_id": f"S{i}", "scenario_name": s["name"], "is_baseline": i == 0,
            "list_price": s["price"], "discount_pct": 0, "price": s["price"],
            "message": message, "changed_variables": {},
        })
    return out


def _headline(people, variant, brief) -> dict:
    sm = summarize(people, variant, brief)
    return {"stated_intent_pct": sm["measures"]["stated_intent_pct"]["value"],
            "interest_pct": sm["measures"]["interest_pct"]["value"],
            "modelled_conversion_pct": sm["measures"]["modelled_conversion_pct"]["value"]}


def _first_round_pct(variant) -> float:
    """Stated intent before any word of mouth, so the two can be told apart."""
    r0 = variant["rounds"][0]
    return round(100 * sum(r["intent"] >= 4 for r in r0.values()) / len(r0), 1)


def _study(people, study_briefs, engine, seed) -> dict:
    """Run every scenario on one population and return the headline per scenario."""
    runs = asyncio.run(_gather(people, study_briefs, engine, seed))
    per = [{"scenario": b["scenario_name"], "first_round_pct": _first_round_pct(v),
            **_headline(people, v, b)}
           for b, v in zip(study_briefs, runs)]
    best = max(per, key=lambda r: r["stated_intent_pct"])
    return {"scenarios": per, "recommended": best["scenario"],
            "headline": per[0]["stated_intent_pct"],
            "headline_first_round": per[0]["first_round_pct"], "gap": round(
                max(r["stated_intent_pct"] for r in per) - min(r["stated_intent_pct"] for r in per), 1)}


async def _gather(people, study_briefs, engine, seed):
    return await asyncio.gather(*[run_variant(people, b, 2, engine, seed=seed) for b in study_briefs])


def _mean(xs):
    return sum(xs) / len(xs)


def _sd(xs):
    m = _mean(xs)
    return (sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5 if len(xs) > 1 else 0.0


def _family(runs: list, reference: dict, label: str, question: str, tested: str) -> dict:
    heads = [r["result"]["headline"] for r in runs]
    spread = round(max(heads) - min(heads), 1)
    flips = [r["label"] for r in runs if r["result"]["recommended"] != reference["recommended"]]
    stable = spread <= TOLERANCE_PP and not (flips and FLIP_IS_FATAL)
    return {
        "family": label, "question": question, "what_varied": tested, "status": "run",
        "runs": [{"label": r["label"], "headline": r["result"]["headline"],
                  "recommended": r["result"]["recommended"], "gap": r["result"]["gap"]} for r in runs],
        "reference": {"label": "reference", "headline": reference["headline"],
                      "recommended": reference["recommended"]},
        "spread_pp": spread, "tolerance_pp": TOLERANCE_PP,
        "recommendation_flips": flips, "stable": stable,
        "verdict": _verdict(stable, spread, flips),
    }


def _verdict(stable, spread, flips) -> str:
    if flips:
        return (f"The recommended scenario changed in {len(flips)} of these runs "
                f"({', '.join(flips)}). The choice between the scenarios is inside the noise of "
                "this test and must not be presented as a decision.")
    if stable:
        return (f"The headline moved {spread} points across these runs, within the {TOLERANCE_PP} "
                "point tolerance, and the recommendation held.")
    return (f"The headline moved {spread} points, wider than the {TOLERANCE_PP} point tolerance. "
            "The level of the number is not reliable even though the ranking held.")


def _skipped(label: str, question: str, tested: str, why: str) -> dict:
    return {"family": label, "question": question, "what_varied": tested, "status": "not_run",
            "runs": [], "spread_pp": None, "tolerance_pp": TOLERANCE_PP,
            "recommendation_flips": [], "stable": None, "verdict": why}


# --------------------------------------------------------------------------- the three families
def sampling_sensitivity(n=DEFAULT_N, engine="rules", seeds=DEFAULT_SEEDS,
                         sizes=DEFAULT_SIZES, category="food") -> list:
    """Resampling, sample size and calibrated selection, each as its own family."""
    study_briefs = briefs(category=category)
    base_people = build_population(n=n, category=category, seed=seeds[0])
    reference = _study(base_people, study_briefs, engine, seed=11)

    resample = []
    for s in seeds[1:]:
        people = build_population(n=n, category=category, seed=s)
        resample.append({"label": f"population seed {s}",
                         "result": _study(people, study_briefs, engine, seed=11)})
    # the simulation's own seed is a separate source of movement from the population draw
    for s in (12, 13):
        resample.append({"label": f"simulation seed {s}",
                         "result": _study(base_people, study_briefs, engine, seed=s)})

    size, noise = [], []
    for m in sorted(set(sizes) | {n}):
        heads, firsts = [], []
        for s in NOISE_SEEDS:
            people = build_population(n=m, category=category, seed=s)
            r = _study(people, study_briefs, engine, seed=11)
            heads.append(r["headline"])
            firsts.append(r["headline_first_round"])
            if m != n and s == seeds[0]:
                size.append({"label": f"n = {m}", "result": r})
        # what a user actually needs to know: how far the headline moves between draws at this n
        noise.append({"n": m, "draws": len(heads), "min": min(heads), "max": max(heads),
                      "mean": round(_mean(heads), 1), "sd_pp": round(_sd(heads), 1),
                      "spread_pp": round(max(heads) - min(heads), 1),
                      "sd_before_word_of_mouth_pp": round(_sd(firsts), 1)})

    calib = []
    for tries in (1, 50):
        people = build_population(n=n, category=category, seed=seeds[0], tries=tries)
        calib.append({"label": f"{tries} candidate sample{'s' if tries > 1 else ''}",
                      "result": _study(people, study_briefs, engine, seed=11)})

    return [
        _family(resample, reference, "resampling",
                "Would another draw of the same audience give the same answer?",
                "population seed and simulation seed, everything else held"),
        {**_family(size, reference, "sample size",
                   "Does the answer depend on how many agents we ran?",
                   f"n in {sorted(set(sizes) | {n})}"),
         "resampling_noise_by_n": noise,
         "guidance": "Read `resampling_noise_by_n` before quoting a headline: it is the spread of "
                     "the same study across independent draws at each sample size, and it is the "
                     "practical precision of the number at that size. `sd_before_word_of_mouth_pp` "
                     "is the same spread measured on the first reaction, before the word-of-mouth "
                     "rounds: comparing the two shows how much of the movement the social model "
                     "adds."},
        _family(calib, reference, "calibrated selection",
                "Is the answer an artefact of picking the candidate sample closest to the "
                "published marginals?",
                "1 candidate sample (selection off) against 50 (selection on)"),
    ]


PROMPT_VARIANTS = [
    ("plain", "", ""),
    ("message added", "أول شهر خصم على التوصيل", ""),
    ("message reworded", "خصم على التوصيل لأول شهر", ""),
    ("notes added", "", "الخدمة متاحة في المدن الكبيرة فقط"),
    ("message and notes", "أول شهر خصم على التوصيل", "الخدمة متاحة في المدن الكبيرة فقط"),
]


def prompt_sensitivity(n=DEFAULT_N, engine="rules", seed=7, category="food") -> list:
    """Same offer, different free text.

    The rules engine never reads the free text, so running these variants there would produce an
    identical number and a false clean bill of health. We report that instead.
    """
    if engine != "llm":
        return [_skipped(
            "prompt wording",
            "Does the answer move when the same offer is worded differently?",
            "advertised message and notes: absent, added, reworded",
            "Not run on the rules engine: free text never enters the rules model, so these "
            "variants would return the same number by construction. The study already marks a "
            "scenario whose only change is its message as untested on the rules engine. Run this "
            "with SES_ENGINE=llm to measure it.")]
    people = build_population(n=n, category=category, seed=seed)
    runs = []
    reference = None
    for label, message, notes in PROMPT_VARIANTS:
        result = _study(people, briefs(category=category, message=message, notes=notes), "llm", seed=11)
        if reference is None:
            reference = result
        else:
            runs.append({"label": label, "result": result})
    return [_family(runs, reference, "prompt wording",
                    "Does the answer move when the same offer is worded differently?",
                    "advertised message and notes: absent, added, reworded")]


def attitude_share_sensitivity(n=DEFAULT_N, seed=7, seeds=DEFAULT_SEEDS, category="food") -> list:
    """Do the modelled attitude shares move when the population is redrawn?

    The study headline cannot answer this: the simulation reads a persona's circumstances, not its
    modelled attitudes, so an attitude that shifted would leave the study headline untouched. The
    attitudes are reported to users in their own right (Population Explorer, Trust Center,
    benchmark), so they get their own resampling test, measured on the benchmark items.
    """
    from services.trust import benchmarks
    keys = sorted({q["attitude_key"] for q in benchmarks.scorable()})
    per_seed = {}
    for s in seeds:
        people = build_population(n=n, category=category, seed=s)
        per_seed[s] = {k: 100 * sum(p["attitudes"][k]["answer"] for p in people) / len(people)
                       for k in keys}
    items = []
    for k in keys:
        vals = [per_seed[s][k] for s in seeds]
        items.append({"attitude_key": k, "min_pct": round(min(vals), 1),
                      "max_pct": round(max(vals), 1), "spread_pp": round(max(vals) - min(vals), 1)})
    items.sort(key=lambda r: -r["spread_pp"])
    worst = items[0]["spread_pp"] if items else 0.0
    stable = worst <= TOLERANCE_PP
    return [{
        "family": "attitude shares", "status": "run",
        "question": "Do the modelled attitude shares move when the population is redrawn?",
        "what_varied": f"population seed in {list(seeds)}, n = {n}, same model",
        "runs": [{"label": f"population seed {s}",
                  "headline": round(sum(per_seed[s].values()) / len(keys), 1),
                  "recommended": "n/a", "gap": None} for s in seeds],
        "reference": {"label": f"population seed {seeds[0]}",
                      "headline": round(sum(per_seed[seeds[0]].values()) / len(keys), 1),
                      "recommended": "n/a"},
        "items": items, "spread_pp": worst, "tolerance_pp": TOLERANCE_PP,
        "recommendation_flips": [], "stable": stable,
        "verdict": (f"The worst-moving benchmark item ({items[0]['attitude_key']}) moved {worst} "
                    f"points across {len(seeds)} draws of {n} agents"
                    + ("." if stable else f", wider than the {TOLERANCE_PP} point tolerance: at "
                       "this sample size an item-level share is not a reportable number.")
                    ) if items else "No scorable benchmark items.",
    }]


# --------------------------------------------------------------------------- runner
def run(n=DEFAULT_N, engine="rules", seed=7, category="food", store=True) -> dict:
    t0 = time.time()
    families = (sampling_sensitivity(n=n, engine=engine, category=category)
                + prompt_sensitivity(n=n, engine=engine, seed=seed, category=category)
                + attitude_share_sensitivity(n=n, seed=seed, category=category))
    run_families = [f for f in families if f["status"] == "run"]
    worst = max((f["spread_pp"] for f in run_families), default=None)
    flips = sorted({f["family"] for f in run_families if f["recommendation_flips"]})
    result = {
        "families": families,
        "headline": {
            "worst_spread_pp": worst,
            "tolerance_pp": TOLERANCE_PP,
            "families_run": len(run_families),
            "families_not_run": len(families) - len(run_families),
            "families_unstable": sorted(f["family"] for f in run_families if not f["stable"]),
            "recommendation_flips_in": flips,
            "all_stable": bool(run_families) and all(f["stable"] for f in run_families),
        },
        "settings": {"n": n, "engine": engine, "seed": seed, "category": category,
                     "scenarios": [s["name"] for s in reference_scenarios()],
                     "code_version": SENSITIVITY_CODE_VERSION},
        "procedure": "docs/methodology/calibration.md",
        "seconds": round(time.time() - t0, 1),
        "label": "Simulated results. These numbers measure how steady the model is, not whether "
                 "it is right; the hold-out benchmark measures accuracy.",
    }
    if store:
        with _db() as c:
            cur = c.execute("insert into sensitivity_results (created, payload) values (?,?)",
                            (time.time(), json.dumps(result, ensure_ascii=False)))
            result["sensitivity_result_id"] = cur.lastrowid
    return result


def latest() -> dict | None:
    with _db() as c:
        row = c.execute("select id, created, payload from sensitivity_results "
                        "order by id desc limit 1").fetchone()
    if not row:
        return None
    out = json.loads(row[2])
    out["sensitivity_result_id"], out["created"] = row[0], row[1]
    return out


_CACHE = {}


def cached(n=DEFAULT_N, engine="rules", seed=7, category="food") -> dict:
    """A stored result if there is one, otherwise one run kept for this process."""
    stored = latest()
    if stored:
        return stored
    key = (n, engine, seed, category)
    if key not in _CACHE:
        _CACHE[key] = run(n=n, engine=engine, seed=seed, category=category)
    return _CACHE[key]


def history(limit: int = 20) -> list:
    with _db() as c:
        return [{"id": i, "created": t,
                 "worst_spread_pp": json.loads(p)["headline"]["worst_spread_pp"],
                 "all_stable": json.loads(p)["headline"]["all_stable"]}
                for i, t, p in c.execute(
                    "select id, created, payload from sensitivity_results order by id desc limit ?",
                    (limit,))]


if __name__ == "__main__":  # pragma: no cover - operator tool
    import sys
    eng = sys.argv[sys.argv.index("--engine") + 1] if "--engine" in sys.argv else (
        "llm" if llm_available() else "rules")
    out = run(engine=eng)
    h = out["headline"]
    print(f"engine={eng} worst spread {h['worst_spread_pp']} pp "
          f"(tolerance {h['tolerance_pp']}), unstable: {h['families_unstable'] or 'none'}, "
          f"flips: {h['recommendation_flips_in'] or 'none'}, not run: {h['families_not_run']}")
    for f in out["families"]:
        print(f"  {f['family']:<22} {f['status']:<8} {f['verdict'][:110]}")
