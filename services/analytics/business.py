"""Business calculations with explicit assumptions (task M3-08; blueprint 7.7 "Business calculations").

    biz = business_case(summary, brief, assumptions)            # one scenario
    rank = rank_scenarios([(summary, brief), ...], assumptions)  # several scenarios, same assumptions

A synthetic simulation gives *stated* intent of simulated people. It does not give market size or real
conversion. Every output here is a formula applied to (a) the simulated stated-intent share and its interval and
(b) assumptions that the user supplies or that are shown as defaults. Nothing is invented:

* No reachable audience given -> volumes are per 1,000 people reached, never a market total.
* No unit cost given -> margin, break-even and profit outputs are `missing`, not zero.
* Every assumption is returned with its value, unit and source (`user`, `default` or `missing`).

Formulas (per month m = 1..H, all buyers reached in month 1, a stated cohort model):
    buyers_1      = reach x coverage x stated_share x conversion
    buyers_m      = buyers_1 x retention^(m-1)                     (one_time offers: buyers only in month 1)
    units_m       = buyers_m x purchases_per_month                 (per_month: 1 unit = 1 month; one_time: 1)
    net_price     = price / (1 + vat)  if prices include VAT, else price
    contribution  = net_price x (1 - variable_cost_pct) - unit_cost - variable_cost_per_unit
    profit_m      = units_m x contribution - fixed_costs_per_month   (launch_costs paid in month 1)
    break-even    = fixed_costs_per_month / contribution units a month; reach needed follows from the funnel
"""

DISCLAIMER = ("Formula-driven projection from simulated stated intent and the assumptions listed; not a market "
              "forecast. Simulated people are not real customers; replace assumptions with pilot data.")
PER = 1000  # normalised audience when no reachable audience is given

# key: (label, unit, default, note)
ASSUMPTIONS = {
    "currency": ("Currency", "", "EGP", "all money values"),
    "price": ("Price per unit", "EGP", None, "from the scenario"),
    "prices_include_vat": ("Prices include VAT", "bool", True, "consumer prices in Egypt are usually quoted VAT-inclusive"),
    "vat_pct": ("VAT rate", "%", None, "not applied until given"),
    "unit_cost": ("Unit cost (cost of goods)", "EGP/unit", None, "required for margin and break-even"),
    "variable_cost_per_unit": ("Other variable cost per unit (delivery, packaging)", "EGP/unit", 0.0, ""),
    "variable_cost_pct": ("Variable cost as % of net price (payment, commission)", "%", 0.0, ""),
    "fixed_costs_per_month": ("Fixed costs per month", "EGP/month", None, "required for break-even"),
    "launch_costs": ("One-time launch costs", "EGP", 0.0, "paid in month 1"),
    "reachable_audience": ("Reachable audience (people)", "people", None, f"not given: volumes are per {PER:,} people reached"),
    "coverage_pct": ("Distribution coverage of the reached audience", "%", 100.0, "share who can actually buy (stock, delivery area)"),
    "conversion_rate": ("Stated intent -> purchase rate", "share", 0.3, "assumed; replace with pilot data"),
    "conversion_low": ("Conversion, low case", "share", None, "default: half the base rate"),
    "conversion_high": ("Conversion, high case", "share", None, "default: 1.5 x the base rate, capped at 1"),
    "purchases_per_month": ("Purchases per buyer per month", "units", None, "from the scenario"),
    "retention_monthly_pct": ("Buyers who keep buying each month", "%", 70.0, "assumed repeat-purchase rate"),
    "horizon_months": ("Time horizon", "months", 12, ""),
}


def _num(x):
    return None if x is None else float(x)


def resolve(brief, assumptions=None):
    """{key: {value, unit, label, source, note}}: the user's values, then the scenario's, then defaults."""
    a = dict(assumptions or {})
    from_brief = {"price": brief.get("price"), "purchases_per_month": brief.get("purchases_per_month"),
                  "conversion_rate": brief.get("conversion_rate")}
    out = {}
    for k, (label, unit, default, note) in ASSUMPTIONS.items():
        if a.get(k) is not None:
            v, src = a[k], "user"
        elif from_brief.get(k) is not None:
            v, src = from_brief[k], "scenario"
        elif default is not None:
            v, src = default, "default"
        else:
            v, src = None, "missing"
        out[k] = {"value": v, "unit": unit, "label": label, "source": src, "note": note}
    base = out["conversion_rate"]["value"]
    for k, f in (("conversion_low", 0.5), ("conversion_high", 1.5)):
        if out[k]["value"] is None and base is not None:
            out[k].update(value=round(min(1.0, base * f), 4), source="default")
    if brief.get("unit") == "one_time":
        out["purchases_per_month"].update(value=1, source="scenario", note="one-time purchase")
    return out


def unit_economics(av):
    """Net price, contribution per unit and margin; None where an input is missing."""
    price = _num(av["price"]["value"])
    vat = _num(av["vat_pct"]["value"])
    net = price / (1 + vat / 100) if (price is not None and vat and av["prices_include_vat"]["value"]) else price
    uc = _num(av["unit_cost"]["value"])
    if net is None or uc is None:
        return {"net_price": None if net is None else round(net, 2), "contribution_per_unit": None, "margin_pct": None,
                "status": "missing", "missing": [k for k in ("price", "unit_cost") if av[k]["value"] is None]}
    contrib = net * (1 - _num(av["variable_cost_pct"]["value"]) / 100) - uc - _num(av["variable_cost_per_unit"]["value"])
    return {"net_price": round(net, 2), "contribution_per_unit": round(contrib, 2),
            "margin_pct": round(100 * contrib / net, 1) if net else None, "status": "derived", "missing": []}


def _monthly(buyers_1, av, unit):
    h = int(av["horizon_months"]["value"])
    ret = _num(av["retention_monthly_pct"]["value"]) / 100
    ppm = _num(av["purchases_per_month"]["value"]) or 1.0
    rows = []
    for m in range(1, h + 1):
        if unit == "one_time":
            buyers = buyers_1 if m == 1 else 0.0
            units = buyers
        else:
            buyers = buyers_1 * ret ** (m - 1)
            units = buyers * (ppm if unit == "per_purchase" else 1.0)
        rows.append({"month": m, "buyers": buyers, "units": units})
    return rows


def projection(stated_pct, av, unit, conversion):
    """Monthly volumes, revenue and profit for one stated-intent share and conversion rate."""
    reach = _num(av["reachable_audience"]["value"])
    per_reach = reach is None
    reach = PER if per_reach else reach
    buyers_1 = reach * _num(av["coverage_pct"]["value"]) / 100 * stated_pct / 100 * conversion
    ue = unit_economics(av)
    price = _num(av["price"]["value"]) or 0.0
    fixed = _num(av["fixed_costs_per_month"]["value"])
    launch = _num(av["launch_costs"]["value"]) or 0.0
    rows, cum, be_month = [], 0.0, None
    for r in _monthly(buyers_1, av, unit):
        rev = r["units"] * price
        row = {"month": r["month"], "buyers": round(r["buyers"], 1), "units": round(r["units"], 1), "revenue": round(rev, 0)}
        if ue["contribution_per_unit"] is not None:
            contrib = r["units"] * ue["contribution_per_unit"]
            row["contribution"] = round(contrib, 0)
            if fixed is not None:
                profit = contrib - fixed - (launch if r["month"] == 1 else 0.0)
                cum += profit
                row["profit"], row["cumulative_profit"] = round(profit, 0), round(cum, 0)
                if be_month is None and cum >= 0:
                    be_month = r["month"]
        rows.append(row)
    tot = lambda k: round(sum(r.get(k, 0) for r in rows), 0) if all(k in r for r in rows) else None  # noqa: E731
    return {"buyers_month1": round(buyers_1, 1), "revenue_total": tot("revenue"), "contribution_total": tot("contribution"),
            "profit_total": tot("profit"), "payback_month": be_month, "months": rows,
            "audience": f"per {PER:,} people reached" if per_reach else f"{int(reach):,} people reached"}


def break_even(av, stated_pct, unit):
    """Units and buyers a month to cover fixed costs, and the reach that would need under the funnel."""
    ue = unit_economics(av)
    fixed = _num(av["fixed_costs_per_month"]["value"])
    c = ue["contribution_per_unit"]
    if c is None or fixed is None:
        return {"status": "missing", "missing": ue["missing"] + (["fixed_costs_per_month"] if fixed is None else []),
                "note": "needs unit cost, price and fixed costs"}
    if c <= 0:
        return {"status": "derived", "units_per_month": None, "buyers_needed": None, "reach_needed": None,
                "note": "contribution per unit is zero or negative: no volume breaks even at this price"}
    units = fixed / c
    ppm = (_num(av["purchases_per_month"]["value"]) or 1.0) if unit == "per_purchase" else 1.0
    buyers = units / ppm
    funnel = _num(av["coverage_pct"]["value"]) / 100 * stated_pct / 100 * _num(av["conversion_rate"]["value"])
    reach = buyers / funnel if funnel > 0 else None
    reach_avail = _num(av["reachable_audience"]["value"])
    return {"status": "derived", "units_per_month": round(units, 1), "buyers_needed": round(buyers, 1),
            "reach_needed": round(reach) if reach is not None else None,
            "reach_needed_vs_audience": (round(reach / reach_avail, 2) if reach is not None and reach_avail else None),
            "note": "steady-state month (fixed costs only; launch costs are in the payback month)"
                    + ("; for a one-time offer every month needs new buyers" if unit == "one_time" else "")}


def segment_opportunity(summary, av, unit):
    """Per supported segment: buyers and contribution per 1,000 people of that segment reached, and an index
    against the whole sample (100 = average)."""
    overall = summary["measures"]["stated_intent_pct"]["value"] or 0
    conv = _num(av["conversion_rate"]["value"])
    cov = _num(av["coverage_pct"]["value"]) / 100
    ue = unit_economics(av)
    ppm = (_num(av["purchases_per_month"]["value"]) or 1.0) if unit == "per_purchase" else 1.0
    n = summary["n"]
    out = []
    for dim, rows in summary["segments"].items():
        for r in rows:
            if not r.get("supported", r["n"] >= 10):
                continue
            buyers = PER * cov * r["interested_pct"] / 100 * conv
            out.append({"dimension": dim, "segment": r["segment"], "n": r["n"], "sample_share_pct": round(100 * r["n"] / n, 1),
                        "stated_intent_pct": r["interested_pct"], "ci": r.get("ci"),
                        "index": round(100 * r["interested_pct"] / overall) if overall else None,
                        "buyers_per_1000_reached": round(buyers, 1),
                        "monthly_contribution_per_1000_reached": (round(buyers * ppm * ue["contribution_per_unit"])
                                                                  if ue["contribution_per_unit"] is not None else None)})
    out.sort(key=lambda s: (-(s["index"] or 0), s["dimension"]))
    return {"rows": out, "note": "segment share of the sample follows the synthetic population, not a measured market size",
            "status": "derived"}


def price_volume(summary, av, unit):
    """Trade-off along the price grid: acceptance (WTP >= price) x conversion x contribution at that price."""
    curve = summary.get("price_curve") or []
    conv = _num(av["conversion_rate"]["value"])
    cov = _num(av["coverage_pct"]["value"]) / 100
    ppm = (_num(av["purchases_per_month"]["value"]) or 1.0) if unit == "per_purchase" else 1.0
    rows = []
    for pt in curve:
        if pt["price"] <= 0:
            continue
        ue = unit_economics({**av, "price": {**av["price"], "value": pt["price"]}})
        buyers = PER * cov * pt["accept_pct"] / 100 * conv
        rows.append({"price": pt["price"], "accept_pct": pt["accept_pct"], "buyers_per_1000_reached": round(buyers, 1),
                     "monthly_revenue_per_1000_reached": round(buyers * ppm * pt["price"]),
                     "monthly_contribution_per_1000_reached": (round(buyers * ppm * ue["contribution_per_unit"])
                                                               if ue["contribution_per_unit"] is not None else None)})
    key = "monthly_contribution_per_1000_reached" if rows and rows[0]["monthly_contribution_per_1000_reached"] is not None \
        else "monthly_revenue_per_1000_reached"
    best = max(rows, key=lambda r: (r[key], -r["price"])) if rows else None
    return {"rows": rows, "best_price": best["price"] if best else None, "optimised": key,
            "method": "acceptance = share whose willingness to pay >= price (behaviour model, uncalibrated) x conversion "
                      "x coverage; same assumptions at every price",
            "status": "derived"}


def readiness(summary, av, ue, be, base):
    """Launch-readiness checklist. The best possible verdict is 'ready for a real-world test': a simulation
    alone never makes an offer ready to launch."""
    m = summary["measures"]
    items = []

    def add(key, label, state, detail):
        items.append({"key": key, "label": label, "state": state, "detail": detail})

    st = m["stated_intent_pct"]["value"]
    ci = summary.get("interested_ci") or [None, None]
    add("demand_signal", "Simulated stated intent", "pass" if st >= 20 else "warn" if st >= 10 else "fail",
        f"{st}% would buy (95% interval {ci[0]}-{ci[1]}%), simulated")
    conf = (summary.get("confidence") or {}).get("label")
    add("confidence", "Confidence of the simulation", "pass" if conf == "moderate" else "warn" if conf else "missing",
        f"confidence {conf}" if conf else "confidence not computed")
    if ue["contribution_per_unit"] is None:
        add("unit_economics", "Positive contribution per unit", "missing", "needs price and unit cost")
    else:
        add("unit_economics", "Positive contribution per unit", "pass" if ue["contribution_per_unit"] > 0 else "fail",
            f"{ue['contribution_per_unit']} {av['currency']['value']} per unit ({ue['margin_pct']}% margin)")
    if be.get("status") != "derived":
        add("break_even", "Break-even within the horizon", "missing", "needs unit cost and fixed costs")
    else:
        pm = base.get("payback_month")
        add("break_even", "Break-even within the horizon", "pass" if pm else "fail",
            f"payback in month {pm}" if pm else f"no payback within {av['horizon_months']['value']} months (base case)")
    obj = summary.get("objections") or []
    top = obj[0] if obj else None
    add("objections", "No single dominant objection", "pass" if not top or top["pct"] < 40 else "warn",
        f"top objection: {top['label']} ({top['pct']}%)" if top else "no objections recorded")
    herd = (summary.get("herding") or {}).get("flag")
    add("herding", "No herding collapse in the social rounds", "warn" if herd else "pass", "herding flag raised" if herd else "ok")
    user_given = [k for k in ("unit_cost", "fixed_costs_per_month", "reachable_audience", "conversion_rate", "retention_monthly_pct")
                  if av[k]["source"] == "user"]
    add("assumptions", "Key assumptions supplied by the business", "pass" if len(user_given) == 5 else "warn",
        f"{len(user_given)} of 5 supplied; others are defaults or missing")
    add("real_world_validation", "Validated with real customers (pilot, survey or sales)", "missing",
        "no real-world evidence loaded: run the suggested validation before launch")
    fails = sum(i["state"] == "fail" for i in items)
    verdict = ("not ready: fix the failed items first" if fails else
               "ready for a real-world test (not for launch): simulation only")
    return {"items": items, "verdict": verdict, "fails": fails,
            "warnings": sum(i["state"] == "warn" for i in items), "missing": sum(i["state"] == "missing" for i in items)}


def business_case(summary, brief, assumptions=None):
    """Everything the business panel shows for one scenario."""
    av = resolve(brief, assumptions)
    unit = brief.get("unit", "per_purchase")
    st = summary["measures"]["stated_intent_pct"]["value"]
    ci = summary.get("interested_ci") or [st, st]
    ue = unit_economics(av)
    cases = {
        "low": projection(ci[0], av, unit, _num(av["conversion_low"]["value"])),
        "base": projection(st, av, unit, _num(av["conversion_rate"]["value"])),
        "high": projection(ci[1], av, unit, _num(av["conversion_high"]["value"])),
    }
    cases["low"]["inputs"] = {"stated_intent_pct": ci[0], "conversion": av["conversion_low"]["value"], "basis": "lower 95% bound"}
    cases["base"]["inputs"] = {"stated_intent_pct": st, "conversion": av["conversion_rate"]["value"], "basis": "point estimate"}
    cases["high"]["inputs"] = {"stated_intent_pct": ci[1], "conversion": av["conversion_high"]["value"], "basis": "upper 95% bound"}
    be = break_even(av, st, unit)
    return {
        "scenario_id": brief.get("scenario_id"), "scenario_name": brief.get("scenario_name"),
        "assumptions": av, "unit_economics": ue, "revenue_scenarios": cases, "break_even": be,
        "segment_opportunity": segment_opportunity(summary, av, unit),
        "price_volume": price_volume(summary, av, unit),
        "readiness": readiness(summary, av, ue, be, cases["base"]),
        "currency": av["currency"]["value"], "status": "assumption", "disclaimer": DISCLAIMER,
    }


def rank_scenarios(pairs, assumptions=None):
    """Rank scenarios by base-case cumulative profit (or contribution, or revenue when costs are missing), with
    the same assumptions applied to each. Scenario prices come from each scenario."""
    cases = [business_case(sm, b, assumptions) for sm, b in pairs]
    first = cases[0]["revenue_scenarios"]["base"]
    key = "profit_total" if first["profit_total"] is not None else \
        "contribution_total" if first["contribution_total"] is not None else "revenue_total"
    rows = [{"scenario_id": c["scenario_id"], "name": c["scenario_name"],
             "value": c["revenue_scenarios"]["base"][key], "low": c["revenue_scenarios"]["low"][key],
             "high": c["revenue_scenarios"]["high"][key], "payback_month": c["revenue_scenarios"]["base"]["payback_month"],
             "readiness": c["readiness"]["verdict"]} for c in cases]
    order = sorted(range(len(rows)), key=lambda i: (-(rows[i]["value"] or 0), i))
    for rank, i in enumerate(order, 1):
        rows[i]["rank"] = rank
    best, second = (rows[order[0]], rows[order[1]]) if len(order) > 1 else (rows[order[0]], None)
    return {"rows": rows, "ranking": [rows[i]["scenario_id"] for i in order], "ranked_by": key,
            "clear_winner": bool(second and best["low"] is not None and second["high"] is not None and best["low"] > second["high"]),
            "note": "clear_winner only when the leader's low case beats the runner-up's high case",
            "cases": cases, "disclaimer": DISCLAIMER}
