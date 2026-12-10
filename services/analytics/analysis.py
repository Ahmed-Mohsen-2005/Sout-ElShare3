"""Analyst agent (deterministic): aggregates reactions into segments, a price curve and decisions.
Works for any offer, governorate (or all Egypt) and sample size."""
from collections import Counter

from services.simulation.consumers.templates import OBJECTIONS
from services.simulation.social.metrics import social_outputs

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
    """95% bootstrap interval (percentage points) for the share of 1s in xs."""
    import random
    if not xs:
        return [0, 0]
    rng, n = random.Random(seed), len(xs)
    means = sorted(sum(rng.choice(xs) for _ in range(n)) / n for _ in range(reps))
    return [round(100 * means[int(0.025 * reps)]), round(100 * means[int(0.975 * reps) - 1])]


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


def _nice_step(top):
    for s in (0.5, 1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000, 10000, 20000, 50000):
        if top / s <= 25:
            return s
    return top / 25


def summarize(people, variant, brief):
    rounds = variant["rounds"]
    final, first = rounds[-1], rounds[0]
    n = len(people)
    by_id = {p["id"]: p for p in people}

    def seg(fn, labels, min_n=1):
        out = []
        for key, label in labels:
            ids = [p["id"] for p in people if fn(p) == key]
            if len(ids) >= min_n:
                out.append({"segment": label, "n": len(ids),
                            "interested_pct": _pct(sum(final[i]["decision"] == "interested" for i in ids), len(ids)),
                            "avg_intent": round(sum(final[i]["intent"] for i in ids) / len(ids), 2)})
        return out

    segments = {
        "Area": seg(lambda p: p["urban"], [(True, "Urban"), (False, "Rural")]),
        "Spending quintile": seg(lambda p: p["quintile"], [(q, f"Q{q}" + (" (poorest)" if q == 1 else " (richest)" if q == 5 else "")) for q in range(1, 6)]),
        "Gender": seg(lambda p: p["gender"], [("female", "Women"), ("male", "Men")]),
        "Age": seg(lambda p: 0 if p["age"] < 30 else 1 if p["age"] < 45 else 2 if p["age"] < 60 else 3,
                   [(0, "20-29"), (1, "30-44"), (2, "45-59"), (3, "60+")]),
        "Internet": seg(lambda p: p["internet"], [(True, "Uses internet"), (False, "Offline")]),
    }
    govs = Counter(p["gov_name"] for p in people)
    if len(govs) > 1:  # national run: show governorates with enough agents to say something
        segments["Governorate"] = sorted(seg(lambda p: p["gov_name"], [(g, g) for g, _ in govs.most_common()], min_n=3),
                                         key=lambda s: -s["n"])

    top = max(brief["price_scale"] * 2, 1)
    step = _nice_step(top)
    grid = [round(i * step, 2) for i in range(int(top / step) + 1)]
    wtps = [final[p["id"]]["wtp_egp"] for p in people]
    curve = [{"price": g, "accept_pct": _pct(sum(w > 0 and w >= g for w in wtps), n)} for g in grid]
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
    return {
        "n": n,
        "measures": measures(final, n, brief.get("conversion_rate", DEFAULT_CONVERSION)),
        "interested_ci": bootstrap_ci(interested, seed=brief.get("seed", 7)),
        "first": {d: _pct(sum(r["decision"] == d for r in first.values()), n) for d in ("interested", "maybe", "no")},
        "final": {d: _pct(sum(r["decision"] == d for r in final.values()), n) for d in ("interested", "maybe", "no")},
        "avg_intent": round(sum(r["intent"] for r in final.values()) / n, 2),
        "median_wtp": pos[len(pos) // 2] if pos else 0,
        "segments": segments,
        "price_curve": curve,
        "objections": objections,
        "transitions": [{"from": a, "to": b, "count": c} for (a, b), c in transitions.items()],
        "switched": switched,
        "quotes": {"interested": quotes("interested"), "maybe": quotes("maybe"), "no": quotes("no")},
        "herding": variant["herding"],
        "message_assessed": (bool(brief.get("creative")) if brief.get("message") else None),
        "social": social_outputs(people, variant, seed=brief.get("seed", 0)),
    }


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
