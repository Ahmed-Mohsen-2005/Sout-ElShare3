"""Analyst agent (deterministic): aggregates reactions into segments, a price curve and decisions.
Works for any offer, governorate (or all Egypt) and sample size."""
from collections import Counter

from services.simulation.consumers.templates import OBJECTIONS
from services.simulation.social.metrics import social_outputs
from services.analytics import stats
from services.analytics.clustering import themes
from services.analytics.pricing import price_response
from services.analytics.segments import largest_gaps, segment_table
from services.analytics.sensitivity import sensitivity

UNIT_EN = {"per_purchase": "per purchase", "per_month": "per month", "one_time": "one-time"}
DEFAULT_CONVERSION = 0.3  # assumption: share of stated "would buy" that converts; editable per study, never presented as data


def interested_in_offer(r):
    """Interest (attention), separate from stated intent: the behaviour model's interest score >= 0.5.
    Reactions from behavioural model 1 have no interest score; they fall back to intent >= 3."""
    s = (r.get("scores") or {}).get("interest")
    return s >= 0.5 if s is not None else r["intent"] >= 3


def measures(final, n, conversion_rate=DEFAULT_CONVERSION):
    """Blueprint principle 3: interest, stated intent, modelled conversion and actual purchases are different measures."""
    interest = _pct(sum(interested_in_offer(r) for r in final.values()), n)
    stated = _pct(sum(r["intent"] >= 4 for r in final.values()), n)
    scored = all((r.get("scores") or {}).get("interest") is not None for r in final.values())
    return {
        "interest_pct": {"value": interest, "status": "derived",
                         "method": "share of agents whose modelled interest score is >= 0.5 (attention, before price weighs fully)"
                         if scored else "share of agents with intent >= 3 of 5 (interested or maybe)"},
        "stated_intent_pct": {"value": stated, "status": "derived", "method": "share of agents who say they would buy (intent >= 4 of 5)"},
        "modelled_conversion_pct": {"value": round(stated * conversion_rate, 1), "status": "assumption",
                                     "method": f"stated intent x {conversion_rate:g} (assumed intent-to-purchase rate; replace with pilot data)"},
        "actual_purchases": {"value": None, "status": "missing", "method": "only from real sales or field data; none loaded"},
    }


def bootstrap_ci(xs, reps=500, seed=7):
    """95% bootstrap interval (whole percentage points) for the share of 1s in xs, from the exact binomial
    resampling distribution (stats.share_interval): the limit of the percentile bootstrap, without its noise."""
    ci = stats.share_interval(xs, seed=seed, reps=reps, key="interested")
    return [round(ci[0]), round(ci[1])] if ci else [0, 0]


def stability(values):
    """Spread of the headline across repeated runs (same population, different behavioural noise seeds)."""
    m = sum(values) / len(values)
    sd = (sum((v - m) ** 2 for v in values) / len(values)) ** 0.5
    return {"runs": len(values), "values": values, "mean": round(m, 1), "sd": round(sd, 1), "min": min(values), "max": max(values)}


def confidence(summary, stab, n, category_status, engine, message_untested):
    """Confidence rubric v1 (docs/methodology/confidence.md). Points, not decoration:
    +1 sample >= 100 agents; +1 repeat-run SD <= 5 points; +1 budget share is published data;
    +1 no herding flag; +1 bootstrap interval narrower than 20 points.
    -2 when the scenario's message cannot be evaluated by the engine used.
    5 = higher, 3-4 = moderate, <= 2 = low. Never higher until a hold-out benchmark exists (M2-09)."""
    reasons, pts = [], 0
    ci = summary["interested_ci"]
    for ok, good, bad in [
        (n >= 100, f"{n} agents", f"only {n} agents (sampling noise)"),
        (stab["sd"] <= 5, f"stable across {stab['runs']} runs (SD {stab['sd']} pts)", f"varies across {stab['runs']} runs (SD {stab['sd']} pts)"),
        (category_status == "published", "budget share from published data", "budget share is an assumption"),
        (not summary["herding"]["flag"], "no herding collapse", "herding flag raised"),
        (ci[1] - ci[0] < 20, f"95% interval {ci[0]}-{ci[1]}%", f"wide 95% interval {ci[0]}-{ci[1]}%"),
    ]:
        pts += ok
        reasons.append(("+ " if ok else "- ") + (good if ok else bad))
    if message_untested or summary.get("message_assessed") is False:
        pts -= 2
        reasons.append("- the ad message is not scored by the behaviour model: the rules engine does not read ad messages "
                       "and LLM agents only word the reactions, so results ignore the wording until a creative assessment runs")
    reasons.append("- no hold-out benchmark yet, so the label is capped at moderate")
    label = "moderate" if pts >= 3 else "low"
    return {"label": label, "points": pts, "reasons": reasons, "rubric": "v1"}


def _pct(n, d):
    return round(100 * n / d) if d else 0




def brand_preference(people, final, seed=7):
    """Preference for the offer over the shopper's current option (behaviour model score >= 0.5). Only defined
    when the study gives a reference price for the current option; otherwise reported as missing."""
    vals = [(final[p["id"]].get("scores") or {}).get("brand_pref") for p in people]
    vals = [v for v in vals if v is not None]
    if not vals:
        return {"prefer_pct": None, "ci": None, "status": "missing",
                "method": "needs a reference price for the current option; none given"}
    flags = [v >= 0.5 for v in vals]
    ci = stats.share_interval(flags, seed=seed, key="brand-pref")
    sw = [(final[p["id"]].get("scores") or {}).get("switching") for p in people]
    sw = [v for v in sw if v is not None]
    return {"prefer_pct": round(100 * sum(flags) / len(flags), 1), "ci": list(ci), "n": len(vals),
            "mean_switching_score": round(sum(sw) / len(sw), 3) if sw else None, "status": "derived",
            "method": "share of agents whose modelled preference for the offer over their current option is >= 0.5"}


def summarize(people, variant, brief, deep=True):
    """Everything the results screens show for one scenario. deep=False skips the costlier extras
    (themes, sensitivity) for repeat runs that only need the headline."""
    rounds = variant["rounds"]
    final, first = rounds[-1], rounds[0]
    n = len(people)
    by_id = {p["id"]: p for p in people}
    seed = brief.get("seed", 7)

    pricing_out = price_response(people, final, brief, seed=seed)
    wtps = [final[p["id"]]["wtp_egp"] for p in people]
    pos = sorted(w for w in wtps if w > 0)

    obj = Counter(final[p["id"]]["objection"] for p in people if final[p["id"]]["decision"] != "interested")
    objections = [{"key": k, "label": OBJECTIONS.get(k, k), "count": c, "pct": _pct(c, n)} for k, c in obj.most_common() if k != "none"]

    transitions = Counter((first[i]["decision"], final[i]["decision"]) for i in final)
    switched = [{"agent_id": i, "name": by_id[i]["name"], "from": first[i]["decision"], "to": final[i]["decision"],
                 "reason": final[i]["reason"], "influenced_by": [x for r in rounds[1:] for x in r[i]["influenced_by"]]}
                for i in final if first[i]["decision"] != final[i]["decision"]]

    def quotes(dec, k=4):
        out = []
        for p in people:
            r = final[p["id"]]
            if r["decision"] == dec:
                out.append({"agent_id": p["id"], "name": p["name"], "text": r["reason"],
                            "who": f"{p['age']}، {p['occupation']}، {p['place']}، أسرة {p['hh_size']} أفراد"})
        return out[:k]

    interested = [1 if final[p["id"]]["decision"] == "interested" else 0 for p in people]
    segments = segment_table(people, final, seed=seed)
    out = {
        "n": n,
        "measures": measures(final, n, brief.get("conversion_rate", DEFAULT_CONVERSION)),
        "interested_ci": bootstrap_ci(interested, seed=seed),
        "interest_ci": list(stats.share_interval([interested_in_offer(final[p["id"]]) for p in people], seed=seed, key="interest")),
        "first": {d: _pct(sum(r["decision"] == d for r in first.values()), n) for d in ("interested", "maybe", "no")},
        "final": {d: _pct(sum(r["decision"] == d for r in final.values()), n) for d in ("interested", "maybe", "no")},
        "avg_intent": round(sum(r["intent"] for r in final.values()) / n, 2),
        "median_wtp": pos[len(pos) // 2] if pos else 0,
        "segments": segments,
        "segment_gaps": largest_gaps(segments),
        "price_curve": pricing_out["curve"],
        "pricing": pricing_out,
        "objections": objections,
        "brand_preference": brand_preference(people, final, seed=seed),
        "transitions": [{"from": a, "to": b, "count": c} for (a, b), c in transitions.items()],
        "switched": switched,
        "quotes": {"interested": quotes("interested"), "maybe": quotes("maybe"), "no": quotes("no")},
        "herding": variant["herding"],
        "message_assessed": (bool(brief.get("creative")) if brief.get("message") else None),
        "social": social_outputs(people, variant, seed=seed),
    }
    if deep:
        out["themes"] = {"objections": themes(people, final, "objections", seed=seed),
                         "motivations": themes(people, final, "motivations", seed=seed)}
        out["sensitivity"] = sensitivity(people, brief, seed=seed, conversion_rate=brief.get("conversion_rate", DEFAULT_CONVERSION))
    return out


def recommend(summaries, briefs):
    """Plain recommendations from N scenarios run on the same population."""
    unit = UNIT_EN[briefs[0]["unit"]]
    rows = []
    for sm, b in zip(summaries, briefs):
        st = sm["measures"]["stated_intent_pct"]["value"]
        rows.append({"name": b["scenario_name"], "price": b["price"], "stated": st, "rev": st * b["price"] / 100, "s": sm, "b": b})
    base = rows[0]
    recs = []
    by_intent = sorted(rows, key=lambda r: -r["stated"])
    by_rev = sorted(rows, key=lambda r: -r["rev"])
    recs.append("Stated intent (would buy): " + "; ".join(f"{r['name']} {r['stated']}% (95% CI {r['s']['interested_ci'][0]}-{r['s']['interested_ci'][1]}%)" for r in rows) + ".")
    recs.append(f"Highest stated intent: {by_intent[0]['name']}. Highest revenue proxy (stated intent x price, per person reached): "
                f"{by_rev[0]['name']} at {by_rev[0]['rev']:.1f} EGP {unit}, if unit costs are equal.")
    for r in rows[1:]:
        d = r["stated"] - base["stated"]
        recs.append(f"{r['name']} vs baseline {base['name']}: {'+' if d >= 0 else ''}{d} points stated intent.")
    for name in ("Area", "Governorate"):
        segs = base["s"]["segments"].get(name, [])
        for seg in segs[:4]:
            vals = []
            for r in rows:
                m = next((x for x in r["s"]["segments"].get(name, []) if x["segment"] == seg["segment"]), None)
                if m:
                    vals.append(f"{r['name']} {m['interested_pct']}%")
            recs.append(f"{seg['segment']} (n={seg['n']}): " + ", ".join(vals) + ".")
    best = by_rev[0]
    if best["s"]["objections"]:
        t = best["s"]["objections"][0]
        recs.append(f"Top remaining objection in {best['name']}: {t['label']} ({t['pct']}% of agents).")
    off = [x for x in base["s"]["segments"]["Internet"] if x["segment"] == "Offline"]
    if off and off[0]["n"] and any(r["b"]["channel"] == "online" for r in rows):
        recs.append(f"{off[0]['n']} of {base['s']['n']} agents are offline: a phone or WhatsApp channel would reach people an app cannot.")
    recs.append(f"Next real-world test: an A/B test of {by_intent[0]['name']} vs {best['name'] if best is not by_intent[0] else base['name']} "
                f"with real customers in the strongest segment, measuring actual purchases (this simulation measures stated intent only).")
    return recs
