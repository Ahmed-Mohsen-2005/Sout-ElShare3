"""Survey-grounded attitudes and consumer state variables (task M2-06; blueprint 7.2, 7.3, 10.1).

Two things live here, and they are kept apart on purpose:

  `attitudes(persona)`   opinions the Arab Barometer also measures. These exist so the platform can
                         be checked against something real: the hold-out benchmark (M2-09, M2-10)
                         scores these against published national percentages. They are predictions,
                         not evidence, and they are labelled `modelled` wherever they appear.

  `consumer_state(persona)`  the 0-1 model variables the simulation uses (price sensitivity, trust
                         propensity, convenience preference, quality priority, category and brand
                         familiarity, awareness). Blueprint 7.3 is explicit that these are model
                         variables, not facts, so each one carries its estimation method.

How an attitude is predicted
----------------------------
A logistic model over centred persona features. The intercept comes from one of two places:

  anchored   a published 2022 figure (the construction set) carried forward to the present with a
             single price-pressure term: log-odds move by beta * ln(CPI_now / CPI_2021_22), beta = 1,
             an a-priori unit elasticity. Applied only to items tagged `economic_hardship`.

  prior      no published anchor exists, so a structural prior is used and recorded with its reason.

Coefficients and intercepts were set once, from the construction-set variables and reasoning about
direction and size, and are **never tuned on the hold-out results**. That rule is what makes the
benchmark in docs/methodology/benchmarks.md mean anything; calibration, when it happens, happens on
a separate calibration set (M2-15, M2-18).
"""
from __future__ import annotations

import math
import random

from services.population.data_sources import AB, PRIORS, inflator

MODEL = PRIORS["attitude_model"]
STATE = PRIORS["consumer_state"]
SENSITIVE = set(PRIORS["sensitive_attributes_never_inferred"]["fields"])

EDU_ORDINAL = {"none": 0, "basic": 1, "secondary": 2, "tertiary": 3}
# Reference person the intercept describes. Every feature is centred on these, binary features
# included, so the intercept is the log-odds for an average Egyptian adult rather than for an
# unusual one. `food_insecure` is centred on the published national rate for the same reason.
REF = {"urban": 0.43, "female": 0.5, "age": 42, "education": 1.6, "employed": 0.5,
       "food_insecure": AB["ran_out_of_food_2022"]}

ATTITUDE_MODEL_VERSION = "attitudes-2"   # v2: unsupported gender coefficients removed (bias audit B-01)


def _logit(p: float) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def _sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def price_pressure() -> float:
    """ln(CPI now / CPI 2021-22) for the overall index: the one term that carries a 2022 anchor forward."""
    pp = MODEL["price_pressure"]
    return pp["beta"] * math.log(inflator(pp["cpi_group"]))


def features(p: dict) -> dict:
    """Centred features. Centring makes the intercept the log-odds for the reference adult."""
    return {
        "food_insecure": (1.0 if p["food_insecure"] else 0.0) - REF["food_insecure"],
        "quintile_c": p["quintile"] - 3,
        "urban_c": (1.0 if p["urban"] else 0.0) - REF["urban"],
        "female_c": (1.0 if p["gender"] == "female" else 0.0) - REF["female"],
        "age_decades_c": (p["age"] - REF["age"]) / 10,
        "education_c": EDU_ORDINAL.get(p.get("education", "basic"), 1) - REF["education"],
        "employed_c": (1.0 if p.get("employed") else 0.0) - REF["employed"],
    }


def intercepts() -> dict:
    """Per-item intercept with the reason it has that value. Computed once per process."""
    out = {}
    anchors = AB.get("anchors_2022", {})
    shift = price_pressure()
    for key, item in MODEL["items"].items():
        if item.get("anchor"):
            base = anchors[item["anchor"]]
            lo = _logit(base)
            applied = shift if item.get("economic_hardship") else 0.0
            out[key] = {
                "value": lo + applied, "kind": "anchored", "anchor": item["anchor"],
                "anchor_value": base,
                "method": (f"logit({base}) from the published 2022 figure"
                           + (f" + {applied:.3f} price pressure (unit elasticity on CPI)" if applied else
                              " (no price-pressure shift: not an economic-hardship item)")),
            }
        else:
            applied = shift if item.get("economic_hardship") else 0.0
            out[key] = {
                "value": _logit(item["prior"]) + applied, "kind": "prior", "anchor": None,
                "anchor_value": None,
                "method": (f"structural prior {item['prior']}: {item.get('_prior_reason', '')}"
                           + (f" + {applied:.3f} price pressure" if applied else "")),
            }
    return out


_INTERCEPTS = None


def _cached_intercepts() -> dict:
    global _INTERCEPTS
    if _INTERCEPTS is None:
        _INTERCEPTS = intercepts()
    return _INTERCEPTS


def probability(persona: dict, key: str) -> float:
    """P(this persona answers yes to this survey item), under the model."""
    item = MODEL["items"][key]
    f = features(persona)
    x = _cached_intercepts()[key]["value"]
    for name, beta in item["coefficients"].items():
        x += beta * f[name]
    return _sigmoid(x)


def attitudes(persona: dict, seed: int = 7) -> dict:
    """Every modelled attitude for one persona: probability, the sampled answer, and provenance."""
    rng = random.Random(f"{persona['id']}|{seed}|attitudes")
    out = {}
    for key, item in MODEL["items"].items():
        p = probability(persona, key)
        meta = _cached_intercepts()[key]
        out[key] = {
            "label": item["label"],
            "probability": round(p, 4),
            "answer": rng.random() < p,
            "status": "modelled",
            "intercept_kind": meta["kind"],
            "method": meta["method"],
            "benchmarked": True,
            "model_version": ATTITUDE_MODEL_VERSION,
        }
    return out


def consumer_state(persona: dict, seed: int = 7) -> dict:
    """The 0-1 model variables the simulation reads (blueprint 7.3), each with its method."""
    rng = random.Random(f"{persona['id']}|{seed}|state")
    f = features(persona)
    out = {}
    for key, spec in STATE.items():
        if key.startswith("_"):
            continue
        v = spec["base"]
        parts = [f"base {spec['base']}"]
        for name, beta in spec.items():
            if name in ("base", "noise") or name.startswith("_"):
                continue
            if name == "online_daily":
                x = 1.0 if persona.get("online_daily") else 0.0
            elif name == "employed":
                x = 1.0 if persona.get("employed") else 0.0
            else:
                x = f[name]
            v += beta * x
            if x:
                parts.append(f"{beta:+g}*{name}")
        noise = spec.get("noise", 0.0)
        v += rng.gauss(0, noise)
        out[key] = {
            "value": round(min(1.0, max(0.0, v)), 3),
            "status": "assumption",
            "method": "; ".join(parts) + (f"; seeded noise sd {noise}" if noise else ""),
        }
    return out


def tone(persona: dict) -> dict:
    """Language and tone settings for the LLM layer (blueprint 7.2 'language and tone settings').

    These shape wording only. They may never change a computed number (blueprint principle 8).
    """
    # Formality is drawn, not decided. Deciding it by education alone made register a class
    # marker: every agent without a degree spoke the same way (bias audit B-04). Education and age
    # still shift the odds, but every level contains both registers, and the draw is seeded by the
    # agent id so it stays reproducible.
    odds = 0.18
    if persona.get("education") == "tertiary":
        odds += 0.3
    elif persona.get("education") in ("secondary", "post_secondary"):
        odds += 0.12
    if persona["age"] >= 40:
        odds += 0.1
    formality = ("formal" if random.Random(f"{persona['id']}|tone").random() < odds
                 else "colloquial")
    if persona["age"] >= 60:
        register = "older speaker, slower, more proverbs"
    elif persona["age"] < 30:
        register = "young speaker, short sentences, some English loanwords"
    else:
        register = "everyday speaker"
    return {
        "language": "egyptian_arabic",
        "dialect_note": "صعيدي" if persona["stratum"].startswith("upper") and not persona["urban"] else
                        ("بحري" if persona["stratum"].startswith("lower") and not persona["urban"] else "قاهري/حضري"),
        "formality": formality,
        "register": register,
        "literacy_note": "avoid written-only vocabulary" if persona.get("education") == "none" else "",
        "status": "assumption",
        "formality_odds": round(odds, 2),
        "method": "set from age, education, stratum and urban/rural; formality is drawn from those "
                  "odds rather than decided by education, so register is not a class marker "
                  "(bias audit B-04); affects wording only, never a computed number",
    }


# Which persona feature carries which subgroup claim. A subgroup difference may only be reported
# as a finding about that group when the coefficient behind it is published evidence, not our
# structural guess (bias audit B-01, docs/methodology/bias-audit.md).
SUBGROUP_FEATURE = {"gender": "female_c", "area": "urban_c", "education": "education_c",
                    "class": "quintile_c", "employment": "employed_c"}


def coefficient_evidence(key: str, feature: str) -> dict:
    """Evidence status and source for one coefficient of one item."""
    ev = MODEL.get("coefficient_evidence", {})
    published = ev.get("published", {}).get(key, {}).get(feature)
    if published:
        return {**published, "feature": feature, "item": key,
                "value": MODEL["items"][key]["coefficients"].get(feature, 0.0)}
    default = ev.get("defaults", {}).get(feature, {"status": "assumption", "source": "unlabelled"})
    return {**default, "feature": feature, "item": key,
            "value": MODEL["items"][key]["coefficients"].get(feature, 0.0)}


def subgroup_reportable(key: str, group: str) -> dict:
    """May a difference between levels of `group` on item `key` be shown to a user as a finding?"""
    feature = SUBGROUP_FEATURE.get(group)
    if feature is None:
        return {"reportable": False, "why": f"no modelled feature carries a {group} difference"}
    ev = coefficient_evidence(key, feature)
    if ev["value"] == 0:
        return {"reportable": False, "status": ev["status"], "coefficient": 0.0,
                "why": f"the model has no {group} term for this item, so any difference between "
                       "the groups in a sample is sampling noise"}
    if ev["status"] == "published":
        return {"reportable": True, "status": "published", "coefficient": ev["value"],
                "why": ev["source"]}
    return {"reportable": False, "status": ev["status"], "coefficient": ev["value"],
            "why": f"the {group} difference on this item comes from a structural assumption, not "
                   f"a published figure: {ev['source']}"}


def model_card() -> dict:
    """What the Trust Center shows about this model (blueprint 7.8 'model version')."""
    pp = MODEL["price_pressure"]
    ints = _cached_intercepts()
    return {
        "version": ATTITUDE_MODEL_VERSION,
        "form": "logistic over centred persona features",
        "features": MODEL["features"],
        "reference_person": REF,
        "price_pressure": {"beta": pp["beta"], "cpi_group": pp["cpi_group"],
                           "value": round(price_pressure(), 4),
                           "method": pp["_method"]},
        "items": [{"key": k, "label": MODEL["items"][k]["label"], "intercept_kind": ints[k]["kind"],
                   "anchor": ints[k]["anchor"], "anchor_value": ints[k]["anchor_value"],
                   "method": ints[k]["method"],
                   "national_prior": round(_sigmoid(ints[k]["value"]), 4),
                   "coefficients": MODEL["items"][k]["coefficients"],
                   "coefficient_evidence": {f: coefficient_evidence(k, f)["status"]
                                            for f in MODEL["items"][k]["coefficients"]}}
                  for k in MODEL["items"]],
        "coefficient_evidence_method": MODEL.get("coefficient_evidence", {}).get("_method", ""),
        "subgroup_reporting": {g: {k: subgroup_reportable(k, g)["reportable"] for k in MODEL["items"]}
                               for g in SUBGROUP_FEATURE},
        "tuning_rule": "intercepts and coefficients are set before scoring and are never fitted on hold-out results",
        "status": "assumption",
    }
