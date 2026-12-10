"""Transparent behavioural score model (tasks M3-01, M3-02; blueprint 7.4, 10.1 layer 3, 10.2, principle 8).

Every number a consumer agent reports comes from here, never from an LLM. The model is the current rules
engine generalised: with only the original offer fields (price, unit, channel, reference price) the
utility is exactly the one of behavioural model 1; every other offer variable adds an explicit term that
is zero when the variable is not set.

    u = fit(persona, offer) + noise - pain(persona, offer, price) + extra_terms(persona, offer)
    stated intent (1-5) = clamp(round(3 + 1.1 u));   interested <=> intent >= 4 <=> u >= 0.5 / 1.1

All coefficients are modelling assumptions (status "assumption"), listed in `Coefficients` with the reason
for each; none is estimated from data yet (see services/simulation/README.md). They can be perturbed for
sensitivity analysis (M3-07) by passing another `Coefficients`.

The persona dict is read-only here: shocks and scenario variables change the offer or a multiplier, never a
stable persona fact (blueprint 7.3).
"""
import math
from dataclasses import asdict, dataclass, replace

MODEL_VERSION = "behavior-2.0"
INTEREST_THRESHOLD_U = 0.5 / 1.1  # u at which round(3 + 1.1u) reaches 4 (documentation; code uses intent_from_u)
POSITIONINGS = ("value", "premium", "convenience", "family", "health", "modern")


@dataclass(frozen=True)
class Coefficients:
    """Behavioural coefficients. Defaults reproduce behavioural model 1 for the original offer fields."""
    # price sensitivity of the persona (multiplies every price pain term)
    sens_base: float = 0.6
    sens_food_insecure: float = 0.8       # ran out of food before money: much more price sensitive
    sens_low_quintile: float = 0.4        # spending quintile 1-2
    sens_top_quintile: float = -0.3       # spending quintile 5
    # relevance of the offer to the household
    fit_base: float = 0.9
    fit_top_quintiles: float = 0.25       # quintile 4-5 can afford new services
    online_daily: float = 0.3             # online/delivery channel, daily internet user
    online_employed: float = 0.4          # online/delivery channel, employed (time-poor); assumption, any gender (bias audit B-05)
    online_urban: float = 0.35            # online/delivery channel, urban
    online_rural: float = -0.55           # online/delivery channel, rural (coverage, habits)
    online_older: float = -0.4            # online/delivery channel, age 60+
    store_urban: float = 0.15
    store_rural: float = -0.2
    offline_online_u: float = -1.2        # online-only offer, persona without internet: cannot use it
    # price pain
    pain_price: float = 0.9               # price relative to the study's price scale
    pain_burden: float = 2.5              # monthly cost relative to the category budget
    pain_gap: float = 0.8                 # price above what the persona pays today
    pain_gap_no_reference: float = 0.4    # gap = 0.4 x price / scale when no reference price is known
    burden_cap: float = 4.0
    one_time_budget_months: float = 3.0   # a one-time purchase is judged against ~3 months of household spending
    # noise and mapping to the 1-5 scale
    noise_sd: float = 0.45
    intent_slope: float = 1.1
    # terms for scenario variables (all zero when the variable is not set)
    delivery_speed: float = 0.5           # x convenience preference x (1 - days/7)
    return_policy: float = 0.6            # x (1 - trust propensity) x min(days, 30)/30
    quality_claim: float = 0.8            # x quality priority x claim strength x credibility
    feature_benefit: float = 0.7          # x stated perceived benefit (0-1)
    packaging: float = 0.4                # x (packaging appeal - 0.5)
    brand_familiarity: float = 0.5        # x familiarity (0-1)
    competitor_pull: float = 0.5          # x competitor strength when the competitor is cheaper
    liquidity: float = 0.5                # big packs need cash up front: x food insecure x (1 - 1/pack size)
    positioning: float = 1.0              # scales the positioning x trait interactions below
    creative: float = 0.8                 # x comprehension x creative quality (M3-11)
    income_price_elasticity: float = 0.5  # price sensitivity x (1 / budget multiplier)^this under an income shock (M3-12);
                                          # 1 without a shock, so model 1 is unchanged
    # how far a social shift (utility units) moves each score's log-odds (M3-05)
    gain_interest: float = 1.0
    gain_value: float = 0.5
    gain_trust: float = 0.5
    gain_brand: float = 0.5
    gain_quality: float = 0.3
    gain_retention: float = 0.3

    def to_dict(self):
        return asdict(self)


DEFAULT = Coefficients()

CATEGORY_TERMS = {  # extra relevance by category, from persona facts (assumptions)
    "food": lambda p: 0.35 * (p["hh_size"] >= 5),
    "restaurants": lambda p: 0.4 * p["urban"] + 0.3 * (p["age"] < 35) + 0.3 * p["employed"] - 0.3 * (p["age"] >= 60),
    "health": lambda p: 0.4 * (p["age"] >= 45),
    "education": lambda p: 0.8 * (p["children"] > 0) - 0.6 * (p["children"] == 0),
    "communication": lambda p: 0.4 * (p["age"] < 35) + 0.3 * p["online_daily"],
    "clothing": lambda p: 0.3 * (p["children"] > 0) + 0.2 * (p["age"] < 35),
    "transport": lambda p: 0.4 * p["employed"] + 0.2 * p["urban"],
    "recreation": lambda p: 0.4 * (p["age"] < 35) - 0.3 * (p["age"] >= 60),
}

POSITIONING_TERMS = {  # positioning x persona trait interactions (assumptions)
    "value": lambda p, t: 0.3 * (t["price_sensitivity"] - 1.0),
    "premium": lambda p, t: 0.6 * (t["quality_value_priority"] - 0.5) - 0.15 * (p["quintile"] <= 2),
    "convenience": lambda p, t: 0.4 * (t["convenience_preference"] - 0.5),
    "family": lambda p, t: 0.3 * (p["hh_size"] >= 4) - 0.1,
    "health": lambda p, t: 0.25 * (p["age"] >= 40) - 0.05,
    "modern": lambda p, t: 0.3 * p["online_daily"] - 0.15,
}

TRAIT_METHODS = {
    "price_sensitivity": "0.6 + 0.8 x food insecure + 0.4 x (quintile <= 2) - 0.3 x (quintile = 5)",
    "trust_propensity": "0.5 + 0.1 x daily internet - 0.1 x (age >= 60) - 0.05 x food insecure + 0.05 x (quintile >= 4), in [0.05, 0.95]",
    "convenience_preference": "0.35 + 0.25 x employed woman + 0.15 x urban + 0.1 x (household >= 5) + 0.1 x (quintile >= 4) + 0.05 x daily internet",
    "quality_value_priority": "0.3 + 0.1 x (quintile - 1): 0 = value first, 1 = quality first",
    "category_familiarity": "0.5 + 0.4 x category relevance term, in [0, 1]",
    "susceptibility": "0.6 if age < 40 else 0.45: weight given to what connected agents say",
}


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def logistic(x):
    return 1 / (1 + math.exp(-clamp(x, -30, 30)))


def logit(p):
    p = clamp(p, 1e-6, 1 - 1e-6)
    return math.log(p / (1 - p))


def intent_from_u(u, coef=DEFAULT):
    return int(clamp(round(3 + coef.intent_slope * u), 1, 5))


def intent_to_decision(i):
    return "interested" if i >= 4 else ("maybe" if i == 3 else "no")


# --------------------------------------------------------------------------- persona traits (model variables)
def traits(p, category=None, coef=DEFAULT):
    """Latent behavioural traits from stable persona facts. Model variables, not facts (blueprint 7.3)."""
    q = p["quintile"]
    cat_term = CATEGORY_TERMS.get(category, lambda _: 0.0)(p) if category else 0.0
    return {
        "price_sensitivity": coef.sens_base + coef.sens_food_insecure * p["food_insecure"]
        + coef.sens_low_quintile * (q <= 2) + coef.sens_top_quintile * (q == 5),
        "trust_propensity": clamp(0.5 + 0.1 * p["online_daily"] - 0.1 * (p["age"] >= 60) - 0.05 * p["food_insecure"]
                                  + 0.05 * (q >= 4), 0.05, 0.95),
        "convenience_preference": clamp(0.35 + 0.25 * p["employed"] + 0.15 * p["urban"] + 0.1 * (p["hh_size"] >= 5)
                                        + 0.1 * (q >= 4) + 0.05 * p["online_daily"], 0.0, 1.0),
        "quality_value_priority": clamp(0.3 + 0.1 * (q - 1), 0.0, 1.0),
        "category_familiarity": clamp(0.5 + 0.4 * cat_term, 0.0, 1.0),
        "susceptibility": 0.6 if p["age"] < 40 else 0.45,
    }


def traits_state(p, category=None, coef=DEFAULT):
    """Traits in the PersonaState / StateVariable shape (value, method, status)."""
    return {k: {"value": round(v, 3), "method": TRAIT_METHODS[k], "status": "assumption"}
            for k, v in traits(p, category, coef).items()}


# --------------------------------------------------------------------------- offer terms
def offer_terms(brief):
    """Normalised scenario variables. Missing optional variables are None and add nothing to the utility."""
    g = brief.get
    pack = max(1.0, float(g("pack_size") or 1))
    income = g("income_shock_pct") or 0.0
    level = g("price_level_shock_pct") or 0.0
    ref = g("reference_price")
    comp = g("competitor_price")
    if ref is not None:
        ref = ref * (1 + level / 100)
    if comp is not None:
        comp = comp * (1 + level / 100)
    eff_ref = min(x for x in (ref, comp) if x is not None) if (ref is not None or comp is not None) else None
    pos = g("positioning")
    return {
        "delivery_fee": float(g("delivery_fee") or 0.0), "delivery_days": g("delivery_days"),
        "return_days": g("return_days"), "pack_size": pack,
        "claim": bool(g("quality_claim")), "claim_strength": g("claim_strength") if g("claim_strength") is not None else 0.5,
        "feature_benefit": g("feature_benefit"), "packaging_appeal": g("packaging_appeal"),
        "brand_familiarity": g("brand_familiarity"), "competitor_price": comp,
        "competitor_strength": g("competitor_strength") if g("competitor_strength") is not None else 0.5,
        "reference": ref, "effective_reference": eff_ref,
        "budget_multiplier": max(0.05, 1 + income / 100), "positioning": pos if pos in POSITIONINGS else None,
        "access_improvement": clamp(float(g("access_improvement") or 0.0), 0.0, 1.0),
        "creative": g("creative"),
    }


def _fit(p, brief, o, coef):
    ch = brief["channel"]
    f = coef.fit_base + CATEGORY_TERMS.get(brief["category"], lambda _: 0.0)(p)
    if ch in ("online", "delivery"):
        f += (coef.online_daily * p["online_daily"] + coef.online_employed * p["employed"]
              + (coef.online_urban if p["urban"] else coef.online_rural * (1 - o["access_improvement"]))
              + coef.online_older * (p["age"] >= 60))
    elif ch == "store":
        f += coef.store_urban if p["urban"] else coef.store_rural * (1 - o["access_improvement"])
    f += coef.fit_top_quintiles * (p["quintile"] >= 4)
    return f


def monthly_cost(price, brief, o=None):
    o = o or offer_terms(brief)
    total = price + o["delivery_fee"]
    u = brief["unit"]
    if u == "per_purchase":
        return total * max(0.25, brief["purchases_per_month"]) / o["pack_size"]
    if u == "per_month":
        return total
    return total / 12.0  # one-time: spread over a year


def _burden(p, brief, price, o, coef):
    if brief["unit"] == "one_time":  # lumpy purchase: judged against ~3 months of household spending
        return min(coef.burden_cap, (price + o["delivery_fee"])
                   / max(coef.one_time_budget_months * p["hh_exp_now"] * o["budget_multiplier"], 1))
    return min(coef.burden_cap, monthly_cost(price, brief, o) / max(p["cat_budget"] * o["budget_multiplier"], 1))


def _price_parts(p, brief, price, o, t, coef):
    """The three price pain components, each already multiplied by price sensitivity."""
    scale = max(brief["price_scale"], 1)
    unit_price = (price + o["delivery_fee"]) / o["pack_size"]
    ref = o["effective_reference"]
    gap = max(0.0, unit_price - ref) / scale if ref is not None else coef.pain_gap_no_reference * price / scale
    s = t["price_sensitivity"] * (1 / o["budget_multiplier"]) ** coef.income_price_elasticity
    return {"price": s * coef.pain_price * price / scale, "burden": s * coef.pain_burden * _burden(p, brief, price, o, coef),
            "gap": s * coef.pain_gap * gap}


def creative_appeal(p, o, coef=DEFAULT):
    """(comprehension, appeal) of the scenario's creative for this persona; (None, 0) without a creative."""
    c = o["creative"]
    if not c:
        return None, 0.0
    d = c["dimensions"]
    exposed_to_jargon = (not p["online_daily"]) or p["age"] >= 60
    comp = clamp(d["clarity"] - d["language_ambiguity"] * (0.35 if exposed_to_jargon else 0.1), 0.0, 1.0)
    quality = ((d["relevance"] - 0.5) + (d["credibility"] - 0.5) + 0.5 * (d["emotional_appeal"] - 0.5)
               + 0.5 * (d["differentiation"] - 0.5) + 0.5 * (d["purchase_motivation"] - 0.5))
    return comp, coef.creative * comp * quality


def _extra_terms(p, brief, price, o, t, coef):
    """Utility terms for scenario variables beyond price/unit/channel/reference. Each is 0 when unset."""
    ch_remote = brief["channel"] in ("online", "delivery")
    x = {}
    if o["delivery_days"] is not None and ch_remote:
        x["delivery_speed"] = coef.delivery_speed * t["convenience_preference"] * (1 - min(float(o["delivery_days"]), 7) / 7)
    if o["return_days"] is not None:
        x["return_policy"] = coef.return_policy * (1 - t["trust_propensity"]) * min(float(o["return_days"]), 30) / 30
    if o["claim"]:
        cred = o["creative"]["dimensions"]["credibility"] if o["creative"] else 0.5
        x["quality_claim"] = coef.quality_claim * t["quality_value_priority"] * o["claim_strength"] * cred
    if o["feature_benefit"] is not None:
        x["feature_benefit"] = coef.feature_benefit * clamp(o["feature_benefit"], 0, 1)
    if o["packaging_appeal"] is not None:
        x["packaging"] = coef.packaging * (clamp(o["packaging_appeal"], 0, 1) - 0.5)
    if o["brand_familiarity"] is not None:
        x["brand_familiarity"] = coef.brand_familiarity * clamp(o["brand_familiarity"], 0, 1)
    if o["competitor_price"] is not None:
        cheaper = (price + o["delivery_fee"]) / o["pack_size"] > o["competitor_price"]
        x["competitor"] = -coef.competitor_pull * clamp(o["competitor_strength"], 0, 1) * (1.0 if cheaper else 0.3)
    if o["pack_size"] > 1:
        x["liquidity"] = -coef.liquidity * p["food_insecure"] * (1 - 1 / o["pack_size"])
    if o["positioning"]:
        x["positioning"] = coef.positioning * POSITIONING_TERMS[o["positioning"]](p, t)
    _, appeal = creative_appeal(p, o, coef)
    if appeal:
        x["creative"] = appeal
    return x


def utility(p, brief, price, noise, coef=DEFAULT, o=None, t=None):
    """Utility of the offer at `price` for persona p. Returns (u, parts) with every component."""
    o = o or offer_terms(brief)
    t = t or traits(p, brief["category"], coef)
    if brief["channel"] == "online" and not p["internet"]:
        return coef.offline_online_u + noise * 0.5, {"unreachable": True}
    fit = _fit(p, brief, o, coef)
    pain = _price_parts(p, brief, price, o, t, coef)
    extra = _extra_terms(p, brief, price, o, t, coef)
    u = fit + noise - sum(pain.values()) + sum(extra.values())
    return u, {"fit": fit, "noise": noise, "pain": pain, "extra": extra, "unreachable": False}


def willingness_to_pay(p, brief, noise, coef=DEFAULT, shift=0.0, o=None, t=None):
    """Highest price at which the agent would still be interested (bisection on the utility, other variables fixed)."""
    o = o or offer_terms(brief)
    t = t or traits(p, brief["category"], coef)
    f = lambda price: intent_from_u(utility(p, brief, price, noise, coef, o, t)[0] + shift, coef) >= 4
    if not f(0.0):
        return 0
    lo, hi = 0.0, brief["price_scale"] * 4
    if f(hi):
        return round(hi)
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) else (lo, mid)
    return round(lo, 1) if brief["price_scale"] < 20 else round(lo)


# --------------------------------------------------------------------------- evaluation
def evaluate(p, brief, noise, coef=DEFAULT, shift=0.0, intent_override=None):
    """Full structured evaluation of one persona for one offer (blueprint 9.4 dimensions).
    `shift` is a social adjustment in utility units (M3-05); 0 for the first reaction.
    `intent_override` is the intent set by the social update rule in later rounds: scores, objections and
    motivations are then computed at that intent instead of re-rounding the shifted utility."""
    o = offer_terms(brief)
    t = traits(p, brief["category"], coef)
    price = brief["price"]
    u, parts = utility(p, brief, price, noise, coef, o, t)
    u += shift
    intent = intent_override if intent_override is not None else intent_from_u(u, coef)
    decision = intent_to_decision(intent)
    comp, appeal = creative_appeal(p, o, coef)
    unreachable = parts["unreachable"]
    pain = parts.get("pain", {"price": 0.0, "burden": 0.0, "gap": 0.0})
    fit = parts.get("fit", 0.0)
    extra = sum(parts.get("extra", {}).values())
    ref = o["effective_reference"]
    scale = max(brief["price_scale"], 1)
    unit_price = (price + o["delivery_fee"]) / o["pack_size"]
    burden = _burden(p, brief, price, o, coef)

    interest = logistic(1.5 * (u + 0.6 * sum(pain.values())))  # attention: price weighs less than for intent
    value = logistic(1.2 * (fit + extra + noise - pain["price"] - pain["gap"]) - 0.6 + coef.gain_value * shift)
    brand_f = o["brand_familiarity"] or 0.0
    claim = 2 * o["claim_strength"] * (o["creative"]["dimensions"]["credibility"] if o["creative"] else 0.5) if o["claim"] else 0.0
    premium = clamp((unit_price - ref) / ref, -1, 1) if ref else 0.0
    pack_app = (o["packaging_appeal"] - 0.5) if o["packaging_appeal"] is not None else 0.0
    quality = logistic(0.9 * claim + 1.0 * brand_f + 0.8 * pack_app + 0.6 * premium
                       + 0.8 * (t["trust_propensity"] - 0.5) + coef.gain_quality * shift)
    ret_term = min(float(o["return_days"]), 30) / 30 if o["return_days"] is not None else 0.0
    cred = (o["creative"]["dimensions"]["credibility"] - 0.5) if o["creative"] else 0.0
    trust = logistic(2.0 * (t["trust_propensity"] - 0.5) + 1.2 * brand_f + 1.5 * ret_term + 1.0 * cred
                     - 0.8 * (brief["channel"] == "online" and not p["online_daily"]) + coef.gain_trust * shift)
    if ref is not None:
        gap_signed = (unit_price - ref) / scale
        brand_pref = logistic(1.5 * (fit - 1.0 + extra - t["price_sensitivity"] * coef.pain_gap * gap_signed) + coef.gain_brand * shift)
        switching = brand_pref * (0.4 + 0.6 * trust)
    else:
        brand_pref = switching = None
    retention = None if brief["unit"] == "one_time" else logistic(
        2.4 * (value - 0.5) + 2.0 * (quality - 0.5) - 1.0 * max(0.0, burden - 1) + coef.gain_retention * shift)
    if unreachable:
        interest, value = min(interest, 0.1), min(value, 0.2)

    scores = {"interest": interest, "value": value, "quality": quality, "trust": trust, "comprehension": comp,
              "brand_pref": brand_pref, "switching": switching, "retention": retention}
    scores = {k: (None if v is None else round(v, 3)) for k, v in scores.items()}

    objections = _objections(p, brief, o, t, intent, fit, pain, scores, unreachable)
    motivations = _motivations(p, brief, o, t, intent, fit, scores, appeal)
    info_needs = _information_needs(p, brief, o, t, intent, scores)
    return {
        "u": round(u, 4), "intent": intent, "decision": decision, "scores": scores,
        "objection": objections[0] if objections else "none", "objections": objections,
        "motivations": motivations, "info_needs": info_needs,
        "drivers": {"fit": round(fit, 3), "noise": round(noise, 3), "price_pain": round(pain["price"], 3),
                    "budget_pain": round(pain["burden"], 3), "gap_pain": round(pain["gap"], 3),
                    **{k: round(v, 3) for k, v in parts.get("extra", {}).items()}, "social_shift": round(shift, 3)},
        "burden": round(burden, 3), "traits": {k: round(v, 3) for k, v in t.items()},
    }


OBJECTION_KEYS = ("price_too_high", "cheaper_alternative", "tight_budget", "no_internet",
                  "not_relevant", "trust_quality", "access")


def _objections(p, brief, o, t, intent, fit, pain, scores, unreachable):
    """Ranked objections from the model's own terms (driver decomposition). Empty when interested."""
    if intent >= 4:
        return []
    if unreachable:
        return ["no_internet"]
    tight = pain["burden"] * (1.0 if p["food_insecure"] and p["quintile"] <= 2 else 0.5)
    cand = {
        "tight_budget": tight,
        "price_too_high": pain["price"],
        "cheaper_alternative": pain["gap"] if o["effective_reference"] is not None else 0.0,
        "not_relevant": max(0.0, 0.9 - fit) * 1.5,
        "access": ((0.55 * (1 - o["access_improvement"])) if (not p["urban"] and brief["channel"] in ("delivery", "store")) else 0.0)
        + (0.2 if (o["delivery_days"] or 0) >= 4 else 0.0),
        "trust_quality": max(0.0, 0.5 - scores["trust"]) * 2,
    }
    ranked = [k for k, v in sorted(cand.items(), key=lambda kv: -kv[1]) if v >= 0.15]
    return ranked[:3] or ["price_too_high"]


MOTIVATION_KEYS = ("convenience", "saves_money", "household_needs", "quality", "trusted_brand",
                   "time_saving", "promotion", "relevant_need", "appealing_message")


def _motivations(p, brief, o, t, intent, fit, scores, appeal):
    if intent < 3:
        return []
    remote = brief["channel"] in ("online", "delivery")
    ref = o["effective_reference"]
    scale = max(brief["price_scale"], 1)
    unit_price = (brief["price"] + o["delivery_fee"]) / o["pack_size"]
    cand = {
        "convenience": t["convenience_preference"] * remote,
        "saves_money": (t["price_sensitivity"] * 0.8 * max(0.0, ref - unit_price) / scale if ref is not None else 0.0)
        + (brief.get("discount_pct") or 0) / 100,
        "household_needs": CATEGORY_TERMS.get(brief["category"], lambda _: 0.0)(p) if p["hh_size"] >= 4 or p["children"] else 0.0,
        "quality": max(0.0, scores["quality"] - 0.4),
        "trusted_brand": o["brand_familiarity"] or 0.0,
        "time_saving": 0.5 * (p["employed"] and remote),
        "promotion": 0.5 if (brief.get("discount_pct") or 0) > 0 else 0.0,
        "relevant_need": max(0.0, fit - 1.1),
        "appealing_message": max(0.0, appeal),
    }
    return [k for k, v in sorted(cand.items(), key=lambda kv: -kv[1]) if v >= 0.2][:3]


INFO_NEED_KEYS = ("quality_proof", "return_policy", "delivery_time", "total_cost", "comparison_with_current",
                  "ordering_help", "clearer_message")


def _information_needs(p, brief, o, t, intent, scores):
    if intent >= 5:
        return []
    remote = brief["channel"] in ("online", "delivery")
    needs = []
    if scores["trust"] < 0.5:
        needs.append("quality_proof")
    if o["return_days"] is None and scores["trust"] < 0.55:
        needs.append("return_policy")
    if remote and o["delivery_days"] is None and t["convenience_preference"] >= 0.5:
        needs.append("delivery_time")
    if o["delivery_fee"] > 0:
        needs.append("total_cost")
    if o["effective_reference"] is None and intent >= 3:
        needs.append("comparison_with_current")
    if brief["channel"] == "online" and p["internet"] and not p["online_daily"]:
        needs.append("ordering_help")
    if scores["comprehension"] is not None and scores["comprehension"] < 0.5:
        needs.append("clearer_message")
    return needs[:3]


def with_coefficients(**changes):
    """A copy of the default coefficients with some values changed (sensitivity analysis)."""
    return replace(DEFAULT, **changes)
