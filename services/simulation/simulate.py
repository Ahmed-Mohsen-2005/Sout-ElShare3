"""Simulator: first reactions + word-of-mouth rounds with herding control, for ANY offer.

Numbers come from behaviour model 2 (services/simulation/behavior/model.py) for both engines; the engine
choice only decides who writes the words (blueprint 10.1 layer 6, principle 8):
  - "rules": Egyptian Arabic templates (no API key needed),
  - "llm":   Claude writes the explanation through the provider abstraction (M1-10), constrained by the
             computed result and checked for mismatches (consumers/explain.py). It cannot change a number.

An offer (brief) is: product, category, price, unit (per purchase / per month / one time),
purchases_per_month, channel (online / delivery / store / any), optional reference_price, city label,
notes, plus optional scenario variables read by the behaviour model (delivery fee and speed, return
policy, pack size, quality claim, feature, packaging, brand familiarity, competitor, economic shock,
positioning, creative assessment).

Herding control: Friedkin-Johnsen anchoring to each agent's own first reaction, max 1 intent point change
per round, and an opinion-diversity monitor.
"""
import asyncio
import math
import os
from pathlib import Path

from services.llm import current_tracker, track
from services.simulation.behavior.model import (DEFAULT, MODEL_VERSION, evaluate, intent_to_decision,  # noqa: F401
                                                willingness_to_pay)
from services.simulation.consumers.explain import Explainer, agent_prompt
from services.simulation.consumers.templates import OBJECTIONS, UNIT_AR, change_reason, first_reason  # noqa: F401
from services.simulation.rng import stream

LAMBDA = 0.4
MAX_STEP = 1
SOCIAL_MODEL_VERSION = f"fj-anchor-{LAMBDA}-step{MAX_STEP}"


def persona_block(p):
    return f"Name: {p['name']} ({p['gender']})\n" + "\n".join(f"- {f['label']}: {f['value']}" for f in p["facts"])


def brief_block(b):
    unit = {"per_purchase": "per purchase/order", "per_month": "per month (subscription)", "one_time": "one-time price"}[b["unit"]]
    ref = f"\nWhat people typically pay today for the closest alternative: {b['reference_price']:g} EGP" if b.get("reference_price") is not None else ""
    disc = f" (list price {b['list_price']:g} EGP, {b['discount_pct']:g}% off)" if b.get("discount_pct") else ""
    msg = f"\nHow it is advertised: {b['message']}" if b.get("message") else ""
    fee = f"\nDelivery fee: {b['delivery_fee']:g} EGP per order" if b.get("delivery_fee") else ""
    return (f"Offer: {b['product']}\nCategory: {b['category_label']}\nWhere: {b['city']}\n"
            f"Price: {b['price']:g} EGP {unit}{disc}{fee}\nTypical use: {b['purchases_per_month']:g} times per month\n"
            f"Sold through: {b['channel']}{ref}{msg}\nNotes: {b.get('notes', '')}")


def llm_available():
    e = os.environ.get("SES_ENGINE", "").lower()
    if e == "rules":
        return False
    if e == "llm":
        return True
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or (Path.home() / ".config" / "anthropic").exists())


def relevant(msgs):
    """Messages that carry information about the offer (an offline neighbour's 'I don't use apps' does not)."""
    return [m for m in msgs if m.get("objection") != "no_internet"]


def _herding_control(initial_intent, prev_intent, proposed):
    anchored = LAMBDA * initial_intent + (1 - LAMBDA) * proposed
    step = max(-MAX_STEP, min(MAX_STEP, round(anchored) - prev_intent))
    return int(min(5, max(1, prev_intent + step)))


def _std(xs):
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / len(xs))


def _compact(agent_id, rnd, ev, wtp, reason, share, influenced_by=(), raw_intent=None, drivers=False):
    r = {"agent_id": agent_id, "round": rnd, "decision": ev["decision"], "intent": ev["intent"], "wtp_egp": wtp,
         "reason": reason, "objection": ev["objection"], "shares_with_friends": share,
         "influenced_by": list(influenced_by), "scores": ev["scores"], "objections": ev["objections"],
         "motivations": ev["motivations"], "info_needs": ev["info_needs"], "text_engine": "rules"}
    if raw_intent is not None:
        r["raw_intent"] = raw_intent
    if drivers:
        r["drivers"], r["traits"] = ev["drivers"], ev["traits"]
    return r


def first_reaction(p, brief, seed, coef=DEFAULT):
    """Round 0 for one persona: behaviour model numbers + rule-template wording. Same draws in every scenario."""
    noise = stream(seed, "utility", p["id"]).gauss(0, coef.noise_sd)
    ev = evaluate(p, brief, noise, coef)
    share = stream(seed, "share", p["id"], 0).random() < (0.75 if p["online_daily"] else 0.4)
    reason = first_reason(p, brief, ev, stream(seed, "text", p["id"], 0))
    r = _compact(p["id"], 0, ev, willingness_to_pay(p, brief, noise, coef), reason, share, drivers=True)
    r["flags"] = _flags(brief)
    return r, noise


def _flags(brief):
    flags = []
    if brief.get("message") and not brief.get("creative"):
        flags.append("ad_message_not_assessed_by_this_engine")
    if brief.get("creative"):
        flags.append(f"creative_scored_by_{brief['creative'].get('method_key', 'heuristic')}")
    return flags


def rules_wom_proposal(p, prev, msgs, rng):
    msgs = relevant(msgs)
    if not msgs:
        return float(prev["intent"])
    s = 0.6 if p["age"] < 40 else 0.45
    nb = sum(m["intent"] for m in msgs) / len(msgs)
    return (1 - s) * prev["intent"] + s * nb + rng.gauss(0, 0.3)


async def run_variant(people, brief, rounds=2, engine="rules", seed=11, progress=None, coef=DEFAULT):
    """Simulate one scenario on a population: round 0 reactions, then `rounds` word-of-mouth rounds."""
    outer = current_tracker()
    with track() as usage:
        out = await _run_variant(people, brief, rounds, engine, seed, progress, coef)
    if outer is not None:  # forward the calls to a run-level tracker opened by the caller
        for c in usage.calls:
            outer.add(c)
    out["llm_usage"] = usage.cost_metadata()
    return out


async def _run_variant(people, brief, rounds, engine, seed, progress, coef):
    by_id = {p["id"]: p for p in people}
    explainer = Explainer(brief_block(brief)) if engine == "llm" else None
    persona_text = {p["id"]: persona_block(p) for p in people} if explainer else {}
    history, noise = [], {}

    cur = {}
    for p in people:
        r, noise[p["id"]] = first_reaction(p, brief, seed, coef)
        cur[p["id"]] = r
    if explainer:
        await explainer.explain([(p, cur[p["id"]], agent_prompt(p, cur[p["id"]], persona_text[p["id"]]), None) for p in people], brief)
        if explainer.calls and explainer.failures == explainer.calls:
            raise RuntimeError("Every LLM call failed, so no LLM result was produced. First error: " + str(explainer.first_error))
    history.append(cur)
    initial = {k: v["intent"] for k, v in cur.items()}
    _emit(progress, brief, 0, cur)

    for rnd in range(1, rounds + 1):
        prev = history[-1]
        res, to_explain = {}, []
        for p in people:
            me = prev[p["id"]]
            msgs = [{**prev[f], "name": by_id[f]["name"], "gender": by_id[f]["gender"]}
                    for f in p.get("friends", []) if f in prev and prev[f]["shares_with_friends"]]
            proposed = rules_wom_proposal(p, me, msgs, stream(seed, "wom", p["id"], rnd))
            intent = _herding_control(initial[p["id"]], me["intent"], proposed)
            shift = (intent - initial[p["id"]]) / coef.intent_slope
            ev = evaluate(p, brief, noise[p["id"]], coef, shift=shift, intent_override=intent)
            direction = (intent > me["intent"]) - (intent < me["intent"])
            heard = sorted([m for m in relevant(msgs) if (m["intent"] - me["intent"]) * direction > 0],
                           key=lambda m: -abs(m["intent"] - me["intent"])) if direction else []
            if direction < 0 and heard and heard[0]["objection"] not in ("none", "no_internet") and intent < 4:
                ev["objection"] = heard[0]["objection"]  # social transmission of the objection that moved the agent
                ev["objections"] = [heard[0]["objection"]] + [o for o in ev["objections"] if o != heard[0]["objection"]][:2]
            wtp = willingness_to_pay(p, brief, noise[p["id"]], coef, shift) if intent != me["intent"] else me["wtp_egp"]
            reason = change_reason(me, intent, heard, stream(seed, "text", p["id"], rnd))
            r = _compact(p["id"], rnd, ev, wtp, reason, me["shares_with_friends"],
                         [m["agent_id"] for m in heard[:3]], raw_intent=round(float(proposed), 2))
            r["flags"] = me.get("flags", [])
            if direction:
                cause = ("word of mouth from " + ", ".join(r["influenced_by"]) if heard else
                         "pulled back toward its own first reaction (anchoring)" if (initial[p["id"]] - me["intent"]) * direction > 0
                         else "individual reconsideration (model noise), no one it heard pushed this way")
                r["state"] = {"change_reason": cause}
            if not direction:  # unchanged agents keep their words, objections and who wrote them
                for k in ("objection", "objections", "motivations", "info_needs"):
                    r[k] = me[k]
                r["text_engine"] = me.get("text_engine", "rules")
                if me.get("engine_note"):
                    r["engine_note"] = me["engine_note"]
            elif explainer:
                to_explain.append((p, r, agent_prompt(p, r, persona_text[p["id"]], heard, me), me))
            res[p["id"]] = r
        if explainer and to_explain:
            await explainer.explain(to_explain, brief)
        history.append(res)
        _emit(progress, brief, rnd, res)

    out = {"brief": brief, "engine": engine, "rounds": history, "herding": _herding_report(history),
           "llm_calls": explainer.calls if explainer else 0, "llm_fallbacks": explainer.failures if explainer else 0,
           "llm_first_error": explainer.first_error if explainer else None,
           "versions": {"behavioral_model": MODEL_VERSION, "social_model": SOCIAL_MODEL_VERSION,
                        "text_engine": engine, "coefficients": coef.to_dict()}}
    if explainer:
        out["explanations"] = explainer.report()
    return out


def _emit(progress, brief, rnd, res):
    """Round-level progress for the live control room (scalar values only)."""
    if progress is None:
        return
    ints = [r["intent"] for r in res.values()]
    progress({"type": "engine_round", "scenario_id": brief.get("scenario_id"), "round": rnd,
              "mean_intent": round(sum(ints) / len(ints), 2), "interested_pct": round(100 * sum(i >= 4 for i in ints) / len(ints), 1)})


def _herding_report(history):
    out = []
    for i, rnd in enumerate(history):
        ints = [r["intent"] for r in rnd.values()]
        raw = [r.get("raw_intent", r["intent"]) for r in rnd.values()]
        out.append({"round": i, "intent_std": round(_std(ints), 2), "raw_std": round(_std(raw), 2),
                    "interested_pct": round(100 * sum(r["decision"] == "interested" for r in rnd.values()) / len(rnd))})
    base = out[0]["intent_std"] or 1
    collapse = round(100 * (1 - out[-1]["intent_std"] / base))
    return {"per_round": out, "diversity_drop_pct": collapse, "flag": collapse > 35,
            "method": f"Friedkin-Johnsen anchoring (lambda={LAMBDA}) to each agent's own first reaction + max {MAX_STEP} intent point change per round"}
