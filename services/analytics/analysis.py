"""Analyst agent (deterministic): aggregates reactions into segments, a price curve and decisions.
Works for any offer, governorate (or all Egypt) and sample size."""
from collections import Counter

from services.simulation.simulate import OBJECTIONS

UNIT_EN = {"per_purchase": "per purchase", "per_month": "per month", "one_time": "one-time"}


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

    return {
        "n": n,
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
    }


def recommend(sa, sb, ba, bb):
    """Plain recommendations from two variants (A and B differ only in price)."""
    unit = UNIT_EN[ba["unit"]]
    pa, pb = ba["price"], bb["price"]
    hi, lo = (sa, sb) if pa >= pb else (sb, sa)
    p_hi, p_lo = max(pa, pb), min(pa, pb)
    recs = []
    d = lo["final"]["interested"] - hi["final"]["interested"]
    recs.append(f"Price {p_hi:g} EGP vs {p_lo:g} EGP ({unit}): 'interested' is {hi['final']['interested']}% vs {lo['final']['interested']}% "
                f"({'+' if d >= 0 else ''}{d} points at the lower price).")
    # revenue proxy: interested share x price
    rev_hi, rev_lo = hi["final"]["interested"] * p_hi, lo["final"]["interested"] * p_lo
    better = f"{p_hi:g}" if rev_hi > rev_lo else f"{p_lo:g}"
    recs.append(f"Revenue proxy (interested % x price): {p_hi:g} EGP gives {rev_hi/100:.1f}, {p_lo:g} EGP gives {rev_lo/100:.1f} per 1 person reached, so {better} EGP earns more if costs are equal.")
    for name in ("Area", "Governorate"):
        sh = {s["segment"]: s for s in hi["segments"].get(name, [])}
        sl = {s["segment"]: s for s in lo["segments"].get(name, [])}
        for k in list(sh)[:4]:
            if k in sl:
                recs.append(f"{k} (n={sh[k]['n']}): {sh[k]['interested_pct']}% at {p_hi:g} EGP vs {sl[k]['interested_pct']}% at {p_lo:g} EGP.")
    if lo["objections"]:
        t = lo["objections"][0]
        recs.append(f"Top remaining objection even at {p_lo:g} EGP: {t['label']} ({t['pct']}% of agents).")
    off = [s for s in sa["segments"]["Internet"] if s["segment"] == "Offline"]
    if off and off[0]["n"] and ba["channel"] == "online":
        recs.append(f"{off[0]['n']} of {sa['n']} agents are offline: a phone or WhatsApp channel would reach people an app cannot.")
    recs.append(f"Median willingness to pay among agents who would pay anything: {hi['median_wtp']:g} EGP {unit}.")
    return recs
