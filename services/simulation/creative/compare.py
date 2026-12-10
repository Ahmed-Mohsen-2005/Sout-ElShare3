"""Compare creatives on one population (task M3-11 done-when: "two ads compared on one population").

    res = await compare_creatives(people, base_offer, creatives, context, engine="rules")

Each creative is one scenario of the scenario engine: same agents, same random draws, same offer; only the
creative (message + assessment) changes, so differences come from the creative alone. The first creative is
the baseline. `exposures` > 1 adds message fatigue (assess.apply_fatigue) to every creative.
"""
from collections import defaultdict

from services.analytics import stats
from services.analytics.segments import dimensions
from services.simulation.behavior.model import creative_appeal, offer_terms
from services.simulation.creative.assess import apply_fatigue, assess, fatigue_curve
from services.simulation.scenarios.engine import build_briefs, run_scenarios

SEGMENT_DIMS = ("Age", "Internet", "Area", "Spending quintile", "Gender")
SHOWN = ("clarity", "comprehension", "language_ambiguity", "relevance", "credibility", "emotional_appeal",
         "differentiation", "purchase_motivation", "memorability_proxy")


def segment_reaction(people, brief, final):
    """Per segment: stated intent and mean modelled comprehension of the creative."""
    o = offer_terms(brief)
    comp = {p["id"]: creative_appeal(p, o)[0] for p in people}
    dims = dimensions(people)
    out = {}
    for dim in SEGMENT_DIMS:
        fn, labels = dims[dim]
        rows = []
        for key, label in labels:
            ids = [p["id"] for p in people if fn(p) == key]
            if not ids:
                continue
            flags = [final[i]["intent"] >= 4 for i in ids]
            rows.append({"segment": label, "n": len(ids), "stated_intent_pct": round(100 * sum(flags) / len(ids), 1),
                         "ci": list(stats.share_interval(flags)), "comprehension": round(sum(comp[i] for i in ids) / len(ids), 3),
                         "supported": len(ids) >= 10})
        out[dim] = rows
    return out


async def compare_creatives(people, base_offer, creatives, context, engine="rules", rounds=2, repeats=2, seed=7,
                            exposures=1, provider=None):
    if not 2 <= len(creatives) <= 6:
        raise ValueError("compare 2 to 6 creatives")
    assessed = []
    for i, c in enumerate(creatives):
        a = await assess({**c, "product": base_offer.get("product")}, engine=engine, provider=provider)
        assessed.append(apply_fatigue(a, exposures) if exposures > 1 else a)
    by_id = {}
    scen = []
    for i, (c, a) in enumerate(zip(creatives, assessed)):
        msg = " . ".join(x for x in (c.get("slogan"), c.get("message")) if x) or f"creative {i + 1}"
        cid = c.get("id") or f"C{i + 1}"
        if cid in by_id:
            raise ValueError(f"duplicate creative id {cid}")
        by_id[cid] = a
        scen.append({"name": c.get("name") or cid, "offer": {"message": msg, "creative_id": cid},
                     "types": ["advertisement"]})
    briefs = build_briefs({**base_offer, "message": scen[0]["offer"]["message"], "creative_id": scen[0]["offer"]["creative_id"]},
                          scen, context, assess=lambda o: by_id[o["creative_id"]])
    res = await run_scenarios(people, briefs, rounds=rounds, engine="rules", seed=seed, repeats=repeats)
    rows = []
    for (c, a), v, cmp in zip(zip(creatives, assessed), res["variants"], res["comparison"]["rows"]):
        sm = v["summary"]
        rows.append({"creative_id": cmp["scenario_id"], "name": cmp["name"], "dimensions": {k: a["dimensions"][k] for k in SHOWN},
                     "stated_intent_pct": sm["measures"]["stated_intent_pct"]["value"], "ci": sm["interested_ci"],
                     "interest_pct": sm["measures"]["interest_pct"]["value"], "rank": cmp["rank"],
                     "vs_baseline": cmp.get("vs_baseline"), "top_objection": (sm["objections"] or [{}])[0].get("label"),
                     "confusing_phrases": a["confusing_phrases"], "interpretations": a["interpretations"],
                     "suggestions": a["suggestions"], "method_key": a["method_key"], "limitations": a["limitations"],
                     "fatigue_curve": fatigue_curve(a), "confidence": sm.get("confidence"),
                     "segments": segment_reaction(people, v["brief"], v["rounds"][-1])})
    best = min(rows, key=lambda r: r["rank"])
    others = [r for r in rows if r is not best]
    clear = all((r.get("vs_baseline") or {}).get("clear", False) for r in rows[1:]) if best is rows[0] else \
        bool((best.get("vs_baseline") or {}).get("clear"))
    gaps = defaultdict(list)
    for dim in SEGMENT_DIMS:
        for seg in best["segments"][dim]:
            if not seg["supported"]:
                continue
            for r in others:
                o = next((x for x in r["segments"][dim] if x["segment"] == seg["segment"]), None)
                if o:
                    gaps[dim].append({"segment": seg["segment"], "best": seg["stated_intent_pct"], "other": r["name"],
                                      "other_pct": o["stated_intent_pct"], "diff_pts": round(seg["stated_intent_pct"] - o["stated_intent_pct"], 1)})
    return {
        "creatives": rows, "best": best["creative_id"], "clear_difference": clear,
        "summary": (f"'{best['name']}' has the highest simulated stated intent ({best['stated_intent_pct']}%)"
                    + ("; the difference vs the other creatives is clear (paired 95% interval excludes 0)." if clear
                       else "; the difference is not clear on this sample: test both with real people.")),
        "segment_differences": dict(gaps), "exposures": exposures,
        "comparison": res["comparison"], "versions": res["versions"],
        "status": "simulated", "method": "each creative run as a scenario on the same population and random draws; "
        "creative dimensions from a rubric over observed cues; stated intent from the behaviour model",
        "limitations": ["simulated people, not a measured audience response", "the rubric is an assumption; calibrate it "
                        "with a real creative test (blueprint 19.2)"],
    }
