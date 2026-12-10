"""Sensitivity analysis of the headline to modelling assumptions (task M3-07; blueprint 7.7, 2.3 principle 4).

One-at-a-time: each behavioural coefficient is moved -25% and +25% while everything else stays fixed, and the
first-reaction stated intent is recomputed for the same agents with the same random draws. Social rounds are
held out (they are tested by the repeat-run stability instead), so the result isolates the individual model.
A large swing means the headline depends on an assumption that real data has not pinned down yet.
"""
from dataclasses import replace

from services.simulation.behavior.model import DEFAULT, intent_from_u, offer_terms, utility
from services.simulation.rng import stream

PARAMETERS = {  # coefficient -> what it stands for
    "pain_price": "weight of price relative to the study's price scale",
    "pain_burden": "weight of the monthly cost against the category budget",
    "pain_gap": "weight of paying more than the current alternative",
    "sens_food_insecure": "extra price sensitivity of food-insecure households",
    "fit_base": "baseline relevance of the offer",
    "online_rural": "penalty for online/delivery offers in rural areas",
    "noise_sd": "spread of individual taste not explained by persona facts",
}
STEP = 0.25
_CACHE = {}


def _stated(people, brief, coef, seed):
    o = offer_terms(brief)
    hits = 0
    for p in people:
        noise = stream(seed, "utility", p["id"]).gauss(0, coef.noise_sd)
        hits += intent_from_u(utility(p, brief, brief["price"], noise, coef, o)[0], coef) >= 4
    return 100 * hits / len(people)


def sensitivity(people, brief, seed=7, coef=DEFAULT, conversion_rate=None):
    key = (tuple(p["id"] for p in people), repr(sorted((k, repr(v)) for k, v in brief.items() if k != "creative")),
           repr(brief.get("creative")), seed, repr(coef))
    if key in _CACHE:
        return _CACHE[key]
    base = _stated(people, brief, coef, seed)
    rows = []
    for name, meaning in PARAMETERS.items():
        v = getattr(coef, name)
        lo_v, hi_v = v * (1 - STEP), v * (1 + STEP)
        lo = _stated(people, brief, replace(coef, **{name: lo_v}), seed)
        hi = _stated(people, brief, replace(coef, **{name: hi_v}), seed)
        rows.append({"parameter": name, "meaning": meaning, "base_value": v, "low_value": round(lo_v, 4), "high_value": round(hi_v, 4),
                     "metric_low": round(lo, 1), "metric_high": round(hi, 1), "swing_pts": round(abs(hi - lo), 1),
                     "status": "assumption"})
    rows.sort(key=lambda r: -r["swing_pts"])
    out = {"metric": "first-reaction stated intent (%)", "base": round(base, 1), "step": f"+/-{int(STEP * 100)}% per coefficient",
           "rows": rows, "most_sensitive": rows[0]["parameter"] if rows else None,
           "method": "one-at-a-time perturbation, same agents and random draws; social rounds held out"}
    if conversion_rate is not None:
        out["conversion"] = {"base_rate": conversion_rate, "low_rate": round(conversion_rate * (1 - STEP), 3),
                             "high_rate": round(conversion_rate * (1 + STEP), 3),
                             "note": "modelled conversion scales linearly with this assumed rate"}
    if len(_CACHE) > 64:
        _CACHE.clear()
    _CACHE[key] = out
    return out
