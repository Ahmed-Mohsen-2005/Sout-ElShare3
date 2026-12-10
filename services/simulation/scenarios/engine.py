"""Scenario engine (task M3-04; blueprint 7.4, 8.8, 10.3, 14.1).

    briefs = build_briefs(base_offer, scenarios, context)          # validated, versioned, baseline first
    result = await run_scenarios(people, briefs, rounds=3, repeats=3, seed=7)

Fair comparison (10.3): one population for every scenario; common random numbers per agent (rng keys never
contain the scenario); only the declared variables change; every stochastic run is repeated with new
behavioural seeds and reported as mean, spread and rank stability. Differences against the baseline use a
paired bootstrap over the same agents.
"""
import asyncio
import hashlib
import json

from services.analytics.business import rank_scenarios
from services.analytics import stats
from services.analytics.analysis import confidence, stability, summarize
from services.population.data_sources import CATS
from services.simulation.behavior.model import DEFAULT
from services.simulation.scenarios.types import TYPES, ScenarioError, validate  # noqa: F401
from services.simulation.simulate import run_variant

OFFER_DEFAULTS = {"reference_price": None, "message": "", "notes": "", "discount_pct": 0, "purchases_per_month": 1,
                  "channel": "online", "unit": "per_purchase"}
ENGINE_VERSION = "scenario-engine-2.0"


def scenario_version(scenario, offer):
    """Content hash of what defines a scenario: change it and the version changes."""
    body = {"offer": {k: v for k, v in sorted(offer.items()) if k != "creative"},
            "types": scenario.get("types") or [], "assumptions": scenario.get("assumptions") or [],
            "hypothetical": bool(scenario.get("hypothetical"))}
    return "sv-" + hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:12]


def _price(offer):
    o = dict(offer)
    if o.get("list_price") is None:
        o["list_price"] = o["price"]
    if o.get("discount_pct"):
        o["price"] = round(o["list_price"] * (1 - o["discount_pct"] / 100), 2)
    return o


def build_briefs(base_offer, scenarios, context, assess=None):
    """Engine briefs for N scenarios, baseline first.

    base_offer: study-level offer (product, category, unit, purchases_per_month, channel, price, ...).
    scenarios:  [{"name", "offer": {variables that differ}, "types": [...], "assumptions": [...], "hypothetical": bool}]
    context:    {"category_label", "city", "conversion_rate", "seed"}
    assess:     optional creative assessor (M3-11), called as assess(offer) for offers with a message.
    """
    if not 1 <= len(scenarios) <= 12:
        raise ScenarioError("use 1 to 12 scenarios")
    offers = [_price({**OFFER_DEFAULTS, **base_offer, **(sc.get("offer") or {})}) for sc in scenarios]
    base = offers[0]
    scale = context.get("price_scale") or max([o["list_price"] for o in offers] + [1])  # a study may pin its scale
    briefs, names = [], set()
    for i, (sc, o) in enumerate(zip(scenarios, offers)):
        name = sc.get("name") or f"S{i}"
        if name in names:
            raise ScenarioError(f"duplicate scenario name '{name}'")
        names.add(name)
        try:
            changed, types = validate(base, o, sc.get("types")) if i else ({}, sc.get("types") or [])
        except ScenarioError as e:
            raise ScenarioError(f"scenario '{name}': {e}") from None
        b = {**o, **context, "scenario_id": f"S{i}", "scenario_name": name, "is_baseline": i == 0,
             "changed_variables": changed, "scenario_types": types, "assumptions": sc.get("assumptions") or [],
             "hypothetical": bool(sc.get("hypothetical")), "version": scenario_version(sc, o), "price_scale": scale}
        if assess and o.get("message"):
            b["creative"] = assess(o)
        briefs.append(b)
    return briefs


def _final_shares(variant):
    final = variant["rounds"][-1]
    n = len(final) or 1
    return (round(100 * sum(r["intent"] >= 4 for r in final.values()) / n, 1),
            round(100 * sum(((r.get("scores") or {}).get("interest") or 0) >= 0.5 for r in final.values()) / n, 1))


async def run_scenarios(people, briefs, rounds=3, engine="rules", seed=7, repeats=3, progress=None, coef=DEFAULT,
                        assumptions=None):
    """Run every scenario on the same population, `repeats` times, and compare them. `assumptions` are the
    business inputs (analytics.business.ASSUMPTIONS); without them the business case shows volumes per 1,000
    people reached and marks cost-based outputs missing."""
    repeats = max(1, repeats)
    main = await asyncio.gather(*[run_variant(people, b, rounds, engine, seed, progress, coef) for b in briefs])
    extra = await asyncio.gather(*[run_variant(people, b, rounds, engine, seed + k, None, coef)
                                   for k in range(1, repeats) for b in briefs])
    reps = [[main[i]] + [extra[(k - 1) * len(briefs) + i] for k in range(1, repeats)] for i in range(len(briefs))]
    variants = []
    for b, v, rr in zip(briefs, main, reps):
        sm = summarize(people, v, b)
        stated = [_final_shares(x)[0] for x in rr]
        sm["stability"] = stability(stated)
        sm["repeat_metrics"] = {"stated_intent_pct": stability(stated), "interest_pct": stability([_final_shares(x)[1] for x in rr])}
        cat = CATS.get(b["category"], {}).get("status", "assumption")
        sm["confidence"] = confidence(sm, sm["stability"], len(people), cat, engine, bool(b.get("message")) and not b.get("creative"))
        variants.append({"brief": b, "summary": sm, "rounds": v["rounds"]})
    business = rank_scenarios([(x["summary"], x["brief"]) for x in variants], assumptions)
    return {"variants": variants, "comparison": compare(people, briefs, reps, seed), "business": business,
            "versions": {"scenario_engine": ENGINE_VERSION, **main[0]["versions"], "seed": seed, "repeats": repeats,
                         "scenario_versions": {b["scenario_id"]: b["version"] for b in briefs}},
            "llm_calls": sum(v["llm_calls"] for v in main + list(extra)),
            "llm_fallbacks": sum(v["llm_fallbacks"] for v in main + list(extra)),
            "llm_first_error": next((v["llm_first_error"] for v in main if v["llm_first_error"]), None)}


def compare(people, briefs, reps, seed=7):
    """Scenario comparison and ranking. reps[i] = runs of scenario i (first = main run)."""
    ids = [p["id"] for p in people]
    base_final = reps[0][0]["rounds"][-1]
    rows = []
    for i, (b, rr) in enumerate(zip(briefs, reps)):
        final = rr[0]["rounds"][-1]
        stated = [_final_shares(x)[0] for x in rr]
        row = {"scenario_id": b["scenario_id"], "name": b["scenario_name"], "types": b.get("scenario_types", []),
               "changed_variables": b.get("changed_variables", {}), "version": b.get("version"),
               "hypothetical": b.get("hypothetical", False),
               "stated_intent_pct": stated[0], "mean_stated_intent_pct": round(stats.mean(stated), 1),
               "sd_stated_intent_pct": round(stats.sd(stated), 1)}
        if i:
            d = stats.paired_difference([int(base_final[a]["intent"] >= 4) for a in ids], [int(final[a]["intent"] >= 4) for a in ids],
                                        seed=seed, key=f"paired-{b['scenario_id']}")
            rep_diffs = [round(s - t, 1) for s, t in zip(stated, [_final_shares(x)[0] for x in reps[0]])]
            same_sign = sum((x > 0) == (d["diff"] > 0) for x in rep_diffs if x) / max(1, sum(1 for x in rep_diffs if x))
            row["vs_baseline"] = {"diff_pts": round(100 * d["diff"], 1), "lower_pts": round(100 * d["lower"], 1),
                                  "upper_pts": round(100 * d["upper"], 1), "method": d["method"],
                                  "repeat_diffs_pts": rep_diffs, "consistent_direction_pct": round(100 * same_sign),
                                  "clear": d["lower"] > 0 or d["upper"] < 0}
        rows.append(row)
    order = sorted(range(len(rows)), key=lambda i: (-rows[i]["mean_stated_intent_pct"], i))
    for rank, i in enumerate(order, 1):
        rows[i]["rank"] = rank
    k = len(reps[0])
    tops = [max(range(len(reps)), key=lambda i: (_final_shares(reps[i][r])[0], -i)) for r in range(k)]
    best = order[0]
    return {"rows": rows, "ranking": [rows[i]["scenario_id"] for i in order],
            "top_scenario": rows[best]["scenario_id"], "top_rank_stability_pct": round(100 * tops.count(best) / k),
            "method": "same population and common random numbers per agent; ranked by mean stated intent across "
                      f"{k} repeated runs; differences vs baseline by paired bootstrap over agents (main run)"}
