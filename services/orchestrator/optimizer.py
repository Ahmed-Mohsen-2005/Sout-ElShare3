"""Autonomous Experiment Optimizer (task M1-15, blueprint 7.11): a transparent heuristic that proposes the next
most informative test from a run's uncertainty, and runs it only after the user approves.

Each candidate states its score formula. Scores compare how much decision uncertainty a test is expected to
remove; they are heuristics, not probabilities. Prices proposed by the optimizer are derived from the run's
simulated willingness to pay and say so.
"""
import math

from services.api.app import schemas as S
from services.api.app.db import list_
from services.api.app.db import models as M

from .council import gather

MAX_REPEATS = 10


def _overlap(a, b):
    if not a or not b:
        return 0.0
    return max(0.0, min(a.upper, b.upper) - max(a.lower, b.lower))


def candidates(s, run_id: str, max_n: int) -> list[S.NextTestCandidate]:
    f = gather(s, run_id)
    run, scen, best = f["run"], f["scenarios"], f["best"]
    out = []
    ranked = sorted(scen, key=lambda x: -(x["stated"] or 0))

    # 1. the top two options cannot be told apart: a larger sample narrows the intervals (width ~ 1/sqrt(n))
    if len(ranked) > 1:
        ov = _overlap(ranked[0]["interval"], ranked[1]["interval"])
        k = min(4, max_n // max(run.sample_size, 1))
        if ov > 0 and k >= 2:
            shrink = 1 - 1 / math.sqrt(k)
            out.append(S.NextTestCandidate(
                id=f"larger_sample:{run.sample_size * k}", kind="larger_sample", runnable=True,
                title=f"Re-run with {run.sample_size * k} agents instead of {run.sample_size}",
                reasoning=f"The 95% intervals of '{ranked[0]['name']}' and '{ranked[1]['name']}' overlap by {ov:g} points, "
                          f"so the ranking may be noise.",
                expected_effect=f"Interval widths shrink by about {100 * shrink:.0f}% (width falls with 1/sqrt(n)).",
                score=round(ov * shrink, 2), score_method="overlap (points) x (1 - 1/sqrt(k)), k = sample-size factor",
                sample_size=run.sample_size * k))

    # 2. results move between repeated runs: more repeats average out behavioural noise
    unstable = max(scen, key=lambda x: x["stability_sd"] or 0)
    if (unstable["stability_sd"] or 0) > 5 and run.repeats < MAX_REPEATS:
        reps = min(MAX_REPEATS, run.repeats * 2)
        shrink = 1 - 1 / math.sqrt(reps / run.repeats)
        out.append(S.NextTestCandidate(
            id=f"more_repeats:{reps}", kind="more_repeats", runnable=True, title=f"Re-run with {reps} repeats instead of {run.repeats}",
            reasoning=f"'{unstable['name']}' varies across repeated runs (SD {unstable['stability_sd']:g} points).",
            expected_effect=f"The spread of the averaged result shrinks by about {100 * shrink:.0f}% (SD of a mean ~ 1/sqrt(repeats)).",
            score=round(unstable["stability_sd"] * shrink, 2), score_method="repeat SD (points) x (1 - 1/sqrt(repeat factor))",
            repeats=reps))

    # 3. the best option is priced above what most payers accept: test a price at the median willingness to pay
    price, wtp = best["price"], best["median_wtp"]
    tested = {x["price"] for x in scen}
    if price and 0 < wtp < price:
        candidate = round(wtp * 2) / 2
        if candidate > 0 and candidate not in tested:
            final = list_(s, S.AgentReaction, run_id=run_id, scenario_id=best["id"], round_number=run.rounds)
            flip = sum(1 for r in final if r.structured_response.willingness_to_pay
                       and candidate <= r.structured_response.willingness_to_pay.value < price)
            share = round(100 * flip / max(len(final), 1), 1)
            sc = s.get(M.Scenario, best["id"])
            offer = S.Offer.model_validate(sc.offer).model_copy(update={"price": candidate, "list_price": None, "discount_pct": 0}) if sc else None
            if offer:
                out.append(S.NextTestCandidate(
                    id=f"price_point:{candidate:g}", kind="price_point", runnable=True,
                    title=f"Add a scenario at {candidate:g} EGP",
                    reasoning=f"'{best['name']}' costs {price:g} EGP but the median willingness to pay among agents who would pay "
                              f"is {wtp:g} EGP (simulated, uncalibrated).",
                    expected_effect=f"{share}% of agents would accept at {candidate:g} EGP but not at {price:g} EGP.",
                    score=share, score_method="share of agents with willingness to pay between the new and the current price (points)",
                    scenario=S.ScenarioCreate(name=f"{candidate:g} EGP (median WTP, derived)", offer=offer)))

    # 4. many agents cannot use an online-only offer: test a phone / delivery channel
    online_only = all(x["channel"] == "online" for x in scen)
    no_net = best["objections"].get("no_internet", 0)
    if online_only and no_net >= 10:
        sc = s.get(M.Scenario, best["id"])
        if sc:
            offer = S.Offer.model_validate(sc.offer).model_copy(update={"channel": "delivery"})
            out.append(S.NextTestCandidate(
                id="channel:delivery", kind="channel", runnable=True, title="Add a phone or WhatsApp ordering scenario",
                reasoning=f"{no_net}% of agents in '{best['name']}' reject it because they do not use the internet; "
                          f"{f['offline_pct']}% of the sample is offline.",
                expected_effect="Shows whether a non-app channel reaches agents an app cannot.",
                score=no_net, score_method="share of agents objecting 'no internet' (points)",
                scenario=S.ScenarioCreate(name=f"{best['name']} via phone/delivery", offer=offer)))

    # 5. what simulation cannot settle
    out.append(S.NextTestCandidate(
        id="real_world_pilot", kind="real_world_pilot", runnable=False, title=f"Pilot '{best['name']}' with real customers",
        reasoning="Modelled conversion uses an assumed intent-to-purchase rate; only real purchases can replace it.",
        expected_effect="Replaces the conversion assumption with measured purchases; no simulation can do this.",
        score=0, score_method="not reducible by simulation"))
    if best["reference_price"] is None:
        out.append(S.NextTestCandidate(
            id="missing_information:reference_price", kind="missing_information", runnable=False,
            title="State what customers pay today for the closest alternative",
            reasoning="Without a reference price, agents judge the price only against their budget.",
            expected_effect="Adds the comparison most customers make; then re-run.", score=0, score_method="information request"))

    return sorted(out, key=lambda c: (not c.runnable, -c.score))


def proposal(s, run_id: str, max_n: int) -> S.NextTestProposal:
    cands = candidates(s, run_id, max_n)
    top = next((c.id for c in cands if c.runnable), None)
    return S.NextTestProposal(run_id=run_id, candidates=cands, recommended=top)
