"""Every analysis value as an `AnalysisResult` row with its interval and method (task M3-07, blueprint 14.1).

    rows = analysis_results(run_id, scenario_id, summary)

Pass the summary of one scenario (analysis.summarize). Rows validate against the shared schema; values the
engine does not have (actual purchases) stay null with status "missing".
"""
from services.analytics.stats import SHARE_METHOD as BOOT, interval



def analysis_results(run_id, scenario_id, sm):
    out = []
    n = sm["n"]

    def add(metric, value, method, segment="all", k=n, unit="pct", status="derived", ci=None, ci_method=BOOT):
        out.append({"id": f"{run_id}:{scenario_id}:{metric}:{segment}", "run_id": run_id, "scenario_id": scenario_id,
                    "metric_name": metric, "segment_key": segment, "metric_value": value, "unit": unit, "n": k,
                    "uncertainty": interval(float(ci[0]), float(ci[1]), ci_method) if ci and None not in ci else None,
                    "method": method, "status": status})

    for key, m in sm["measures"].items():
        ci = sm.get("interested_ci") if key == "stated_intent_pct" else sm.get("interest_ci") if key == "interest_pct" else None
        add(key, m["value"], m["method"], unit="count" if key == "actual_purchases" else "pct", status=m["status"], ci=ci,
            ci_method=BOOT)
    if sm.get("stability"):
        st = sm["stability"]
        add("stated_intent_pct_repeat_mean", st["mean"], f"mean over {st['runs']} repeated runs (new behavioural seeds)",
            ci=[st["min"], st["max"]], ci_method=f"min-max over {st['runs']} repeated runs")
    for dim, rows in sm["segments"].items():
        for r in rows:
            seg = f"{dim}={r['segment']}"
            add("stated_intent_pct", r["interested_pct"], "share of agents in the segment with intent >= 4 (final round)"
                + ("" if r.get("supported", True) else "; not supported: " + "; ".join(r.get("warnings", []))),
                segment=seg, k=r["n"], ci=r.get("ci"))
            if "interest_pct" in r:
                add("interest_pct", r["interest_pct"], "share of agents in the segment with interest score >= 0.5", segment=seg, k=r["n"])
    for pt in sm["price_curve"]:
        add(f"accept_pct@{pt['price']:g}", pt["accept_pct"], "share of agents whose willingness to pay is >= this price",
            ci=[pt["lower"], pt["upper"]] if "lower" in pt else None, ci_method="bootstrap over agents, 200 resamples, 95%")
    pr = sm.get("pricing") or {}
    wtp = pr.get("wtp") or {}
    add("median_wtp_egp", sm["median_wtp"], "median willingness to pay among agents who would pay anything (uncalibrated)",
        unit="egp", ci=wtp.get("median_ci"), ci_method="bootstrap of the median, 95%")
    for q, v in (wtp.get("quantiles") or {}).items():
        if v is not None:
            add(f"wtp_p{q}_egp", v, f"{q}th percentile of positive willingness to pay (uncalibrated)", unit="egp", k=wtp["n_positive"])
    if pr.get("price_at_50pct") is not None:
        add("price_at_50pct_acceptance_egp", pr["price_at_50pct"], "logistic fit to the acceptance curve", unit="egp")
    if pr.get("revenue_proxy_max_price") is not None:
        add("revenue_proxy_max_price_egp", pr["revenue_proxy_max_price"], pr["revenue_proxy_method"], unit="egp",
            ci=pr.get("revenue_proxy_max_price_ci"), ci_method="bootstrap over agents of the maximising grid price")
    if pr.get("elasticity_at_price") is not None:
        add("acceptance_elasticity", pr["elasticity_at_price"], f"arc elasticity of acceptance between {pr['elasticity_between']} EGP", unit="score")
    for group, th in (sm.get("themes") or {}).items():
        for t in th.get("themes", []):
            add(f"{group}_theme_pct", t["pct"], f"share of {group} agents in theme '{t['label_ar']}' ({th['method']})",
                segment=f"theme={t['theme']}", k=th["n"], ci=t["ci"])
    bp = sm.get("brand_preference")
    if bp and bp.get("prefer_pct") is not None:
        add("brand_preference_pct", bp["prefer_pct"], bp["method"], ci=bp["ci"])
    so = sm.get("social") or {}
    if so:
        oc = so["opinion_change"]
        add("opinion_change_pct", oc["decision_changed_pct"], "agents whose decision differs between round 0 and the last round",
            status="derived")
        add("polarization_final", so["polarization"]["final"], so["polarization"]["method"], unit="score")
    return out


def comparison_results(run_id, comparison, n):
    """Scenario comparison rows (scenarios.engine.compare): the paired difference vs baseline and the rank."""
    out = []
    for r in comparison["rows"]:
        sid = r["scenario_id"]
        out.append({"id": f"{run_id}:{sid}:rank:all", "run_id": run_id, "scenario_id": sid, "metric_name": "scenario_rank",
                    "segment_key": "all", "metric_value": r["rank"], "unit": "count", "n": n, "uncertainty": None,
                    "method": comparison["method"], "status": "derived"})
        vb = r.get("vs_baseline")
        if vb:
            out.append({"id": f"{run_id}:{sid}:stated_intent_diff_pts:all", "run_id": run_id, "scenario_id": sid,
                        "metric_name": "stated_intent_diff_vs_baseline_pts", "segment_key": "all", "metric_value": vb["diff_pts"],
                        "unit": "pct", "n": n, "uncertainty": interval(vb["lower_pts"], vb["upper_pts"], vb["method"]),
                        "method": "difference in stated intent share vs the baseline scenario, same agents", "status": "derived"})
    return out


def business_results(run_id, scenario_id, biz, n):
    """Business-case rows (analytics.business.business_case). All carry status 'assumption': they are formulas
    on simulated stated intent and assumed inputs, not measured market values."""
    out = []
    cur = biz["currency"]

    def add(metric, value, method, unit="egp", lo=None, hi=None):
        out.append({"id": f"{run_id}:{scenario_id}:{metric}:all", "run_id": run_id, "scenario_id": scenario_id,
                    "metric_name": metric, "segment_key": "all", "metric_value": value, "unit": unit, "n": n,
                    "uncertainty": (interval(float(lo), float(hi), "low/high cases: 95% stated-intent bounds x assumed conversion range")
                                    if lo is not None and hi is not None and lo <= value <= hi else None),
                    "method": method, "status": "assumption" if value is not None else "missing"})

    ue = biz["unit_economics"]
    add("contribution_per_unit_" + cur.lower(), ue["contribution_per_unit"], "net price x (1 - variable %) - unit cost - variable cost per unit")
    rs = biz["revenue_scenarios"]
    aud = rs["base"]["audience"]
    for k, metric in (("revenue_total", "revenue_total"), ("profit_total", "profit_total")):
        v = rs["base"][k]
        add(f"{metric}_{cur.lower()}", v, f"{biz['assumptions']['horizon_months']['value']}-month total, {aud}, base case",
            lo=rs["low"][k], hi=rs["high"][k])
    be = biz["break_even"]
    if be.get("status") == "derived":
        add("break_even_units_per_month", be["units_per_month"], "fixed costs per month / contribution per unit", unit="count")
    return out
