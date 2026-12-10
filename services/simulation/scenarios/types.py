"""Scenario types and validation (task M3-04; blueprint 7.4 "Scenario types", 10.3, 17.1 scenario validation).

A scenario declares which types it tests. Only the offer variables those types own may differ from the
baseline: every other variable is held fixed, so a difference in results can be attributed to the tested
change (blueprint 10.3). Variables that define the study itself (product, category, unit, use frequency)
can never change between scenarios.
"""
from services.simulation.behavior.model import POSITIONINGS

TYPES = {
    "price_change": {"variables": ["price", "list_price"], "label": "Price increase or decrease"},
    "discount_promotion": {"variables": ["discount_pct", "price", "list_price"], "label": "Discount or promotion"},
    "bundle_pack_size": {"variables": ["pack_size", "price", "list_price"], "label": "Bundle or package size"},
    "product_feature": {"variables": ["feature", "feature_benefit"], "label": "Product feature"},
    "quality_claim": {"variables": ["quality_claim", "claim_strength"], "label": "Product quality claim"},
    "packaging": {"variables": ["packaging", "packaging_appeal"], "label": "Packaging change"},
    "brand_name": {"variables": ["brand_name", "brand_familiarity"], "label": "Brand name"},
    "slogan": {"variables": ["message"], "label": "Slogan"},
    "advertisement": {"variables": ["message", "creative_id"], "label": "Advertisement"},
    "delivery_fee": {"variables": ["delivery_fee"], "label": "Delivery fee"},
    "delivery_speed": {"variables": ["delivery_days", "access_improvement"], "label": "Delivery speed or availability"},
    "return_policy": {"variables": ["return_days"], "label": "Return policy"},
    "distribution_channel": {"variables": ["channel"], "label": "Distribution channel"},
    "competitor_entry": {"variables": ["competitor_name", "competitor_price", "competitor_strength", "reference_price"],
                         "label": "Competitor entry"},
    "economic_shock": {"variables": ["income_shock_pct", "price_level_shock_pct", "reference_price"],
                       "label": "Economic or supply shock"},
    "positioning": {"variables": ["positioning"], "label": "New market positioning"},
}
FIXED = ("product", "category", "unit", "purchases_per_month")
VARIABLES = sorted({v for t in TYPES.values() for v in t["variables"]})

RANGES = {  # (min, max) for numeric variables; None = no bound
    "price": (0, None), "list_price": (0, None), "discount_pct": (0, 90), "pack_size": (1, 100),
    "feature_benefit": (0, 1), "claim_strength": (0, 1), "packaging_appeal": (0, 1), "brand_familiarity": (0, 1),
    "delivery_fee": (0, None), "delivery_days": (0, 60), "access_improvement": (0, 1), "return_days": (0, 365),
    "competitor_price": (0, None), "competitor_strength": (0, 1), "reference_price": (0, None),
    "income_shock_pct": (-90, 100), "price_level_shock_pct": (-50, 300),
}
CHANNELS = ("online", "delivery", "store", "any")


class ScenarioError(ValueError):
    pass


def check_values(offer):
    """Range and enum checks for every scenario variable present in an offer."""
    errors = []
    for k, (lo, hi) in RANGES.items():
        v = offer.get(k)
        if v is None:
            continue
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            errors.append(f"{k} must be a number")
        elif (lo is not None and v < lo) or (hi is not None and v > hi):
            errors.append(f"{k}={v} is outside [{lo}, {'any' if hi is None else hi}]")
    if offer.get("channel") is not None and offer["channel"] not in CHANNELS:
        errors.append(f"channel must be one of {CHANNELS}")
    if offer.get("positioning") is not None and offer["positioning"] not in POSITIONINGS:
        errors.append(f"positioning must be one of {POSITIONINGS}")
    if offer.get("discount_pct") and offer.get("list_price") is None:
        errors.append("a discount needs list_price; the price after discount is computed")
    return errors


def changed_variables(baseline, offer):
    keys = sorted((set(baseline) | set(offer)) - {"creative"})
    return {k: offer.get(k) for k in keys if offer.get(k) != baseline.get(k)}


def infer_types(changed):
    """The smallest set of types that owns every changed variable (for scenarios that declare none)."""
    out = []
    for k in changed:
        if any(k in TYPES[t]["variables"] for t in out):
            continue
        t = next((t for t, d in TYPES.items() if k in d["variables"]), None)
        if t:
            out.append(t)
    return out


def validate(baseline, offer, types=None):
    """Return (changed_variables, types). Raises ScenarioError listing every problem at once."""
    errors = check_values(offer)
    for t in types or []:
        if t not in TYPES:
            errors.append(f"unknown scenario type '{t}'")
    changed = changed_variables(baseline, offer)
    fixed = [k for k in FIXED if k in changed]
    if fixed:
        errors.append(f"{fixed} define the study and cannot change between scenarios")
    unknown = [k for k in changed if k not in VARIABLES and k not in FIXED and k not in ("notes", "name")]
    if unknown:
        errors.append(f"{unknown} are not scenario variables")
    declared = list(types) if types else infer_types(changed)
    allowed = {v for t in declared if t in TYPES for v in TYPES[t]["variables"]}
    untested = [k for k in changed if k in VARIABLES and k not in allowed]
    if untested:
        errors.append(f"{untested} change but are not owned by the tested types {declared}: keep non-tested variables fixed")
    if errors:
        raise ScenarioError("; ".join(errors))
    return changed, declared
