"""Adversarial Consumer Council (task M1-14, blueprint 7.10): stress-tests a run's result through analytical
lenses (price skeptic, quality skeptic, trust skeptic, convenience skeptic, competitor advocate,
low-awareness consumer, household budget critic).

The lenses are ways of reading the stored evidence, not measured population segments. Every number comes
from the stored run; an LLM (role "council") may only reword a lens's argument, and wording that contains a
number not present in the lens's evidence is discarded in favour of the rule text.
"""
import re
from collections import Counter

from pydantic import BaseModel

from services.api.app import schemas as S
from services.api.app.db import get, list_
from services.api.app.db import models as M
from services.llm import get_provider, track

LENSES = {
    "price_skeptic": "Price skeptic",
    "quality_skeptic": "Quality skeptic",
    "trust_skeptic": "Trust skeptic",
    "convenience_skeptic": "Convenience skeptic",
    "competitor_advocate": "Competitor advocate",
    "low_awareness_consumer": "Low-awareness consumer",
    "household_budget_critic": "Household budget critic",
}
SYSTEM = ("You voice one analytical lens of an adversarial review of a simulated Egyptian consumer study. Rewrite the "
          "argument in two plain sentences. Use only the numbers given in the evidence; add no new numbers, facts or "
          "claims about real consumers. Say the results are simulated if you mention them.")


class Wording(BaseModel):
    argument: str


def _pct(n, d):
    return round(100 * n / d, 1) if d else 0.0


def _severity(share):
    """Rule: >= 30 high, >= 15 medium, else low. The input is the share of agents affected (%); for the household
    budget lens, the larger of that and the stated-intent gap (points) between the poorest and richest quintiles."""
    return "high" if share >= 30 else "medium" if share >= 15 else "low"


def _numbers(text):
    return {float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)}


def gather(s, run_id: str) -> dict:
    """Facts the lenses argue from, all read from the stored run."""
    run = get(s, S.SimulationRun, run_id)
    row = s.get(M.SimulationRun, run_id)
    personas = {p.id: p for p in list_(s, S.Persona, run_id=run_id)}
    study = get(s, S.Study, run.study_id) if run.study_id else None
    scen = []
    for sid in run.scenario_ids:
        sc = get(s, S.Scenario, sid)
        res = get(s, S.ScenarioResult, run_id, sid)
        final = list_(s, S.AgentReaction, run_id=run_id, scenario_id=sid, round_number=run.rounds)
        objections = Counter(o for r in final for o in r.structured_response.objections if o != "none")
        wtps = sorted(r.structured_response.willingness_to_pay.value for r in final
                      if r.structured_response.willingness_to_pay and r.structured_response.willingness_to_pay.value > 0)
        maybe = sum(r.structured_response.stated_purchase_intent == "maybe" for r in final)
        q = {k: [r for r in final if personas[r.persona_id].profile.expenditure_quintile in k] for k in ((1, 2), (4, 5))}
        scen.append({
            "id": sid, "name": sc.name if sc else row.request.get("product", sid),
            "price": sc.offer.price if sc else None, "channel": sc.offer.channel if sc else row.request.get("channel"),
            "reference_price": sc.offer.reference_price if sc else row.request.get("reference_price"),
            "n": len(final), "stated": res.measures.stated_intent_pct.value, "interval": res.stated_intent_interval,
            "stability_sd": res.stability.sd if res.stability else None, "confidence": res.confidence.label,
            "objections": {k: _pct(v, len(final)) for k, v in objections.items()},
            "maybe_pct": _pct(maybe, len(final)), "median_wtp": wtps[len(wtps) // 2] if wtps else 0,
            "low_q_intent": _pct(sum(r.structured_response.intent >= 4 for r in q[(1, 2)]), len(q[(1, 2)])),
            "high_q_intent": _pct(sum(r.structured_response.intent >= 4 for r in q[(4, 5)]), len(q[(4, 5)])),
        })
    offline = _pct(sum(not p.profile.internet for p in personas.values()), len(personas))
    tv = _pct(sum(p.profile.news_source == "التليفزيون" for p in personas.values()), len(personas))
    best = max(scen, key=lambda x: x["stated"] or 0)
    brief = study.brief if study else None
    return {"run": run, "scenarios": scen, "best": best, "offline_pct": offline, "tv_news_pct": tv,
            "brief": brief, "recommendations": row.recommendations}


def _lens(key, b: dict, f: dict) -> S.CouncilLens:
    o = b["objections"]
    price_share = o.get("price_too_high", 0) + o.get("cheaper_alternative", 0) + o.get("tight_budget", 0)
    ev = lambda fact, value: S.CouncilEvidence(fact=fact, value=value, ref=b["id"])
    if key == "price_skeptic":
        share = price_share
        arg = (f"In '{b['name']}', {share}% of simulated agents object on price, budget or a cheaper alternative, and the "
               f"median willingness to pay among those who would pay is {b['median_wtp']:g} EGP against a price of {b['price']:g} EGP.")
        evidence = [ev("price, budget or cheaper-alternative objections (% of agents)", share),
                    ev("median willingness to pay (EGP)", b["median_wtp"]), ev("price (EGP)", b["price"])]
    elif key == "quality_skeptic":
        share = o.get("trust_quality", 0)
        arg = f"{share}% of simulated agents in '{b['name']}' doubt the quality and want someone they know to try it first."
        evidence = [ev("trust or quality objections (% of agents)", share)]
    elif key == "trust_skeptic":
        share = b["maybe_pct"]
        arg = (f"{share}% of simulated agents in '{b['name']}' stay at 'maybe' after word of mouth: interest without commitment, "
               f"which real purchases may not follow.")
        evidence = [ev("agents still at 'maybe' in the final round (%)", share)]
    elif key == "convenience_skeptic":
        share = o.get("access", 0) + o.get("no_internet", 0)
        arg = (f"{share}% of simulated agents in '{b['name']}' cannot use or reach the offer (no internet or access), and "
               f"{f['offline_pct']}% of the sample is offline.")
        evidence = [ev("access or no-internet objections (% of agents)", share), ev("offline personas (%)", f["offline_pct"])]
    elif key == "competitor_advocate":
        share = o.get("cheaper_alternative", 0)
        named = ", ".join(f["brief"].competitors) if f["brief"] and f["brief"].competitors else ""
        arg = (f"{share}% of simulated agents in '{b['name']}' prefer a cheaper alternative they already use"
               + (f"; named competitors: {named}." if named else "; the brief names no competitor, so this pressure is untested."))
        evidence = [ev("cheaper-alternative objections (% of agents)", share)]
    elif key == "low_awareness_consumer":
        share = f["tv_news_pct"]
        arg = (f"{share}% of the simulated sample gets news mainly from TV and {f['offline_pct']}% is offline: an online-only "
               f"launch would not reach them unless the channel changes.")
        evidence = [ev("personas whose main news source is TV (%)", share), ev("offline personas (%)", f["offline_pct"])]
    else:  # household_budget_critic
        gap = round(b["high_q_intent"] - b["low_q_intent"], 1)
        share = o.get("tight_budget", 0)
        arg = (f"Stated intent in '{b['name']}' is {b['low_q_intent']}% in the two poorest spending quintiles against "
               f"{b['high_q_intent']}% in the two richest; {share}% of agents say the budget cannot carry it.")
        evidence = [ev("stated intent, quintiles 1-2 (%)", b["low_q_intent"]), ev("stated intent, quintiles 4-5 (%)", b["high_q_intent"]),
                    ev("tight-budget objections (% of agents)", share)]
        share = max(share, gap)
    return S.CouncilLens(lens=key, label=LENSES[key], argument=arg, evidence=evidence, severity=_severity(share))


def _sections(f: dict):
    b, scen = f["best"], f["scenarios"]
    brief = f["brief"]
    strongest = sorted(((k, v, s["name"]) for s in scen for k, v in s["objections"].items()), key=lambda x: -x[1])[:3]
    if b["price"] is not None and b["price"] > b["median_wtp"]:
        failure = [f"The price of '{b['name']}' ({b['price']:g} EGP) is already above the median willingness to pay among "
                   f"agents who would pay ({b['median_wtp']:g} EGP): demand rests on a minority and a price rise would shrink it."]
    else:
        failure = [f"If the price of '{b['name']}' rises above the median willingness to pay ({b['median_wtp']:g} EGP), "
                   f"fewer agents accept it (see the pricing curve)."]
    if f["offline_pct"] >= 15 and b["channel"] == "online":
        failure.append(f"If offline households matter to the business, an online-only channel misses {f['offline_pct']}% of this sample.")
    if b["reference_price"] is None:
        failure.append("If customers compare with a cheaper current option, the result may not hold: no reference price was given.")
    contradictory = []
    for s in scen:
        if s["stability_sd"] is not None and s["stability_sd"] > 5:
            contradictory.append(f"'{s['name']}' varies across repeated runs (SD {s['stability_sd']:g} points): the ranking may not be stable.")
        if s["interval"] and s is not b and s["interval"].upper >= (b["interval"].lower if b["interval"] else 0):
            contradictory.append(f"The 95% intervals of '{s['name']}' and '{b['name']}' overlap: the difference may be noise.")
    from services.api.app.api.v1.trust_reports import benchmark_sentence, m2_benchmark
    contradictory.append(f"Confidence for '{b['name']}' is {b['confidence']}: {benchmark_sentence(m2_benchmark())}.")
    unanswered = []
    if brief is None or not brief.success_metric:
        unanswered.append("What result would count as success (target conversion, revenue, share)?")
    if brief is None or not brief.competitors:
        unanswered.append("Which competitors or current habits does the offer replace?")
    if b["reference_price"] is None:
        unanswered.append("What do customers pay today for the closest alternative?")
    unanswered.append("What does one order or subscription cost to serve (needed for margin and break-even)?")
    experiments = [f"Run '{b['name']}' with real customers in a small area and measure actual purchases; the proposition fails "
                   f"if purchases fall clearly below the modelled conversion.",
                   f"A/B test the price of '{b['name']}' around {b['median_wtp']:g} EGP with real customers to see whether demand drops as simulated.",
                   "Interview 10 to 15 target customers about the top objection before spending on a launch."]
    return ([S.CouncilObjection(objection=k, scenario=n, pct=v) for k, v, n in strongest], failure, contradictory, unanswered, experiments)


async def convene(s, run_id: str, use_llm: bool) -> S.CouncilReport:
    f = gather(s, run_id)
    lenses = [_lens(k, f["best"], f) for k in LENSES]
    usage = None
    if use_llm:
        with track() as t:
            for i, lens in enumerate(lenses):
                allowed = {e.value for e in lens.evidence if isinstance(e.value, (int, float))} | _numbers(lens.argument)
                try:
                    w = await get_provider().parse(role="council", user=f"Lens: {lens.label}\nRule text: {lens.argument}\n"
                                                   f"Evidence: {[e.model_dump() for e in lens.evidence]}",
                                                   output_format=Wording, system=SYSTEM, prompt_id="council_v1")
                    if _numbers(w.argument) <= allowed:  # the model may not introduce a number
                        lenses[i] = lens.model_copy(update={"argument": w.argument, "worded_by": "llm"})
                except Exception:
                    pass
        usage = t.report()
    strongest, failure, contradictory, unanswered, experiments = _sections(f)
    return S.CouncilReport(run_id=run_id, scenario_reviewed=f["best"]["id"], lenses=lenses, strongest_objections=strongest,
                           failure_conditions=failure, contradictory_evidence=contradictory,
                           unanswered_questions=unanswered, disproving_experiments=experiments, llm_usage=usage)
