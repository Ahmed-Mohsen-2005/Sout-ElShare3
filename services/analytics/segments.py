"""Segment analysis with intervals and support limits (task M3-07; blueprint 7.7, 8.5, 2.3 principle 4).

A segment value is shown with a 95% bootstrap interval. Segments with fewer than MIN_N agents are kept but
marked unsupported. Governorate comparisons carry a precision warning: persona spending is drawn from HIECS
*regional* strata, so differences between governorates of one region come only from their urban share and
sampling noise, not from governorate-level survey evidence (blueprint 8.5: never imply that precision).
"""
from collections import Counter

from services.analytics import stats

MIN_N = 10
GOV_WARNING = ("spending is grounded at HIECS region level: governorates in one region differ only by urban share "
               "and sampling noise, not by governorate survey evidence")


def _age(p):
    return 0 if p["age"] < 30 else 1 if p["age"] < 45 else 2 if p["age"] < 60 else 3


def dimensions(people):
    dims = {
        "Area": (lambda p: p["urban"], [(True, "Urban"), (False, "Rural")]),
        "Spending quintile": (lambda p: p["quintile"],
                              [(q, f"Q{q}" + (" (poorest)" if q == 1 else " (richest)" if q == 5 else "")) for q in range(1, 6)]),
        "Gender": (lambda p: p["gender"], [("female", "Women"), ("male", "Men")]),
        "Age": (_age, [(0, "20-29"), (1, "30-44"), (2, "45-59"), (3, "60+")]),
        "Internet": (lambda p: p["internet"], [(True, "Uses internet"), (False, "Offline")]),
        "HIECS region": (lambda p: p["stratum"], [(s, s.replace("_", " ")) for s in sorted({p["stratum"] for p in people})]),
        "Household size": (lambda p: 0 if p["hh_size"] <= 2 else 1 if p["hh_size"] <= 4 else 2,
                           [(0, "1-2 people"), (1, "3-4 people"), (2, "5+ people")]),
        "Children": (lambda p: p["children"] > 0, [(True, "With children"), (False, "No children")]),
        "Food insecurity": (lambda p: p["food_insecure"], [(True, "Ran out of food money"), (False, "Did not")]),
        "News source": (lambda p: p.get("news"), [(x, x) for x in sorted({p.get("news") for p in people if p.get("news")})]),
    }
    govs = Counter(p["gov_name"] for p in people)
    if len(govs) > 1:
        dims["Governorate"] = (lambda p: p["gov_name"], [(g, g) for g, _ in govs.most_common()])
    return dims


def segment_table(people, final, seed=7):
    """{dimension: [row]} where row has the legacy keys (segment, n, interested_pct, avg_intent) plus
    interval, interest, median WTP, top objection and support flags."""
    from services.analytics.analysis import interested_in_offer  # local: analysis imports this module
    out = {}
    for dim, (fn, labels) in dimensions(people).items():
        rows = []
        for key, label in labels:
            ids = [p["id"] for p in people if fn(p) == key]
            if not ids or (dim == "Governorate" and len(ids) < 3):
                continue
            k = len(ids)
            stated = [final[i]["intent"] >= 4 for i in ids]
            ci = stats.share_interval(stated, seed=seed, key=f"seg-{dim}-{label}")
            wtps = sorted(final[i]["wtp_egp"] for i in ids if final[i]["wtp_egp"] > 0)
            obj = Counter(final[i]["objection"] for i in ids if final[i]["intent"] < 4 and final[i]["objection"] != "none")
            warn = []
            if k < MIN_N:
                warn.append(f"only {k} agents: too few to compare")
            if dim == "Governorate":
                warn.append(GOV_WARNING)
            rows.append({"segment": label, "n": k, "interested_pct": round(100 * sum(stated) / k),
                         "avg_intent": round(sum(final[i]["intent"] for i in ids) / k, 2),
                         "ci": list(ci), "interest_pct": round(100 * sum(interested_in_offer(final[i]) for i in ids) / k),
                         "median_wtp": stats.quantile(wtps, 0.5) if wtps else 0,
                         "top_objection": obj.most_common(1)[0][0] if obj else None,
                         "supported": k >= MIN_N and dim != "Governorate", "warnings": warn})
        if dim == "Governorate":
            rows.sort(key=lambda s: -s["n"])
        if rows:
            out[dim] = rows
    return out


def largest_gaps(table, top=5):
    """Biggest supported differences in stated intent between segments of one dimension (both intervals shown)."""
    gaps = []
    for dim, rows in table.items():
        ok = [r for r in rows if r["supported"]]
        if len(ok) < 2:
            continue
        hi, lo = max(ok, key=lambda r: r["interested_pct"]), min(ok, key=lambda r: r["interested_pct"])
        gaps.append({"dimension": dim, "high": hi["segment"], "high_pct": hi["interested_pct"], "high_ci": hi["ci"],
                     "low": lo["segment"], "low_pct": lo["interested_pct"], "low_ci": lo["ci"],
                     "gap_pts": hi["interested_pct"] - lo["interested_pct"],
                     "intervals_overlap": hi["ci"][0] <= lo["ci"][1]})
    return sorted(gaps, key=lambda g: -g["gap_pts"])[:top]
