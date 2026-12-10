"""Parallel Egypt / alternate futures (task M3-12; blueprint 7.9).

    res = await run_futures(people, base_offer, context, futures=["higher_price_pressure", ...])

The same synthetic population and random draws are run under explicit hypothetical market conditions. Each
future is a scenario of the scenario engine with `hypothetical=True`, its changed variables and a plain list of
the assumptions it makes. Futures are what-if conditions chosen by the user, not predictions: every output says
"hypothetical, not a forecast", and the observed data behind the population (data provenance) is unchanged and
reported separately. Sensitivity: each future with a magnitude is re-run at 0.5x and 1.5x its magnitude, so the
user sees how much the conclusion depends on the size of the assumed change.
"""
from services.simulation.behavior.model import POSITIONINGS
from services.simulation.scenarios.engine import build_briefs, run_scenarios

LABEL = "hypothetical, not a forecast"


def _higher_price_pressure(o, m):
    p = round(o["price"] * (1 + m / 100), 2)
    return ({"price": p, "list_price": p, "price_level_shock_pct": m}, ["economic_shock", "price_change"],
            [f"market prices in the category rise {m:g}%", f"your price rises with them to {p:g} EGP"])


def _lower_purchasing_power(o, m):
    return ({"income_shock_pct": -m}, ["economic_shock"], [f"household spending power falls {m:g}% in real terms"])


def _competitor_promotion(o, m):
    cp = round(o["price"] * (1 - m / 100), 2)
    return ({"competitor_name": "Competitor (hypothetical)", "competitor_price": cp, "competitor_strength": 0.7},
            ["competitor_entry"], [f"a competitor promotes a similar offer at {cp:g} EGP ({m:g}% below your price)",
                                   "competitor strength 0.7 (assumed)"])


def _better_delivery(o, m):
    a = round(min(1.0, m / 100), 2)
    return ({"delivery_days": 1, "access_improvement": a}, ["delivery_speed"],
            ["next-day delivery", f"{m:g}% of the rural access gap closed"])


def _positioning(o, m):
    return ({"positioning": m}, ["positioning"], [f"the offer is positioned as '{m}'"])


FUTURES = {  # key: (name, builder, default magnitude, magnitude unit; None = categorical)
    "higher_price_pressure": ("Higher price pressure", _higher_price_pressure, 25, "% price rise"),
    "lower_purchasing_power": ("Lower purchasing power", _lower_purchasing_power, 15, "% real income fall"),
    "competitor_promotion": ("Competitor promotion", _competitor_promotion, 20, "% competitor discount"),
    "better_delivery": ("Better delivery availability", _better_delivery, 50, "% access gap closed"),
    "positioning": ("Different positioning", _positioning, "value", None),
}


def future_scenarios(base_offer, futures=None, magnitudes=None, scale=1.0):
    """Scenario specs for build_briefs: baseline first, then each future (magnitudes x scale)."""
    futures = futures or list(FUTURES)
    magnitudes = magnitudes or {}
    out = [{"name": "Baseline (today's conditions)", "assumptions": ["conditions as in the study inputs"]}]
    for key in futures:
        if key not in FUTURES:
            raise ValueError(f"unknown future '{key}'; known: {sorted(FUTURES)}")
        name, build, default, unit = FUTURES[key]
        m = magnitudes.get(key, default)
        if unit is None:
            if m not in POSITIONINGS:
                raise ValueError(f"positioning must be one of {POSITIONINGS}")
        else:
            m = m * scale
        offer, types, assumptions = build(base_offer, m)
        out.append({"name": name, "offer": offer, "types": types, "hypothetical": True, "future": key, "magnitude": m,
                    "assumptions": assumptions + [LABEL]})
    return out


async def run_futures(people, base_offer, context, futures=None, magnitudes=None, rounds=2, repeats=2, seed=7,
                      sensitivity=True, data_provenance=None):
    specs = future_scenarios(base_offer, futures, magnitudes)
    # price scale pinned to the study's own price: the baseline does not depend on which futures are chosen, and
    # the sensitivity re-runs score prices on the same model
    context = {**context, "price_scale": context.get("price_scale") or max(base_offer.get("list_price") or base_offer["price"], 1)}
    res = await run_scenarios(people, build_briefs(base_offer, specs, context), rounds=rounds, seed=seed, repeats=repeats)
    rows = []
    for sp, v, cmp in zip(specs, res["variants"], res["comparison"]["rows"]):
        sm = v["summary"]
        rows.append({"scenario_id": cmp["scenario_id"], "future": sp.get("future", "baseline"), "name": sp["name"],
                     "label": LABEL if sp.get("hypothetical") else "study conditions",
                     "changed_assumptions": sp["assumptions"], "changed_variables": v["brief"]["changed_variables"],
                     "magnitude": sp.get("magnitude"), "stated_intent_pct": sm["measures"]["stated_intent_pct"]["value"],
                     "ci": sm["interested_ci"], "interest_pct": sm["measures"]["interest_pct"]["value"],
                     "vs_baseline": cmp.get("vs_baseline"), "top_objection": (sm["objections"] or [{}])[0].get("label"),
                     "status": "assumption" if sp.get("hypothetical") else "derived"})
    if sensitivity:
        for r in rows[1:]:
            key = r["future"]
            unit = FUTURES[key][3]
            if unit is None:
                continue
            pts = [{"magnitude": r["magnitude"], "stated_intent_pct": r["stated_intent_pct"]}]
            for f in (0.5, 1.5):
                sp = future_scenarios(base_offer, [key], magnitudes, scale=f)
                alt = await run_scenarios(people, build_briefs(base_offer, sp, context), rounds=rounds, seed=seed, repeats=1)
                pts.append({"magnitude": sp[1]["magnitude"], "stated_intent_pct": alt["variants"][1]["summary"]["measures"]["stated_intent_pct"]["value"]})
            pts.sort(key=lambda x: x["magnitude"])
            lo, hi = pts[0], pts[-1]
            r["sensitivity"] = {"points": pts, "unit": unit,
                                "pts_per_unit": round((hi["stated_intent_pct"] - lo["stated_intent_pct"]) / (hi["magnitude"] - lo["magnitude"]), 3)
                                if hi["magnitude"] != lo["magnitude"] else None,
                                "method": "same future re-run at 0.5x and 1.5x its magnitude (main seed, one run each)"}
    base = rows[0]["stated_intent_pct"]
    worst = min(rows[1:], key=lambda r: r["stated_intent_pct"], default=None)
    best = max(rows[1:], key=lambda r: r["stated_intent_pct"], default=None)
    return {
        "futures": rows, "label": LABEL, "baseline_stated_intent_pct": base,
        "range_pts": [round(worst["stated_intent_pct"] - base, 1), round(best["stated_intent_pct"] - base, 1)] if worst else None,
        "most_harmful": worst["future"] if worst and worst["stated_intent_pct"] < base else None,
        "most_helpful": best["future"] if best and best["stated_intent_pct"] > base else None,
        "observed_data": {"data_provenance": data_provenance or [],
                          "note": "the population and its data sources are the same in every future; only the listed "
                                  "assumptions change"},
        "comparison": res["comparison"], "versions": res["versions"], "status": "simulated",
        "disclaimer": "Hypothetical futures are what-if conditions, not forecasts of what will happen in Egypt.",
    }
