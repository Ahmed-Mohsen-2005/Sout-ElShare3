"""Explicit, testable social update rule (task M3-05; blueprint 7.5, rule 7). An LLM may later explain a
change in words; it never computes one.

For agent i in round t, with y = stated intent (1-5) and y0 its first reaction:

  exposure     each contact j who shares an opinion about the offer is heard with
               p = min(1, 0.3 + 0.7 w(j->i))                                   (edge weight, graph.py)
  trust        tau_j = w(j->i) x (0.5 + trust_propensity_i) x repeat_j x (NEG_BIAS if y_j < y_i)
               repeat_j = 1 / (1 + REPEAT_DECAY x times i already heard j)      (repeated exposure)
  signal       m_i = sum(tau_j y_j) / sum(tau_j)
  social pull  sigma_i (m_i - y_i),  sigma_i = susceptibility_i x (1 - PRIOR_RESIST x |y0_i - 3| / 2)
  household    h_i (H_i - y_i),  h_i = HOUSEHOLD_W x min(household size - 1, 4) / 4,
               H_i = noise-free model intent 3 + 1.1 u (household discussion removes individual noise)
  noise        N(0, WOM_NOISE) when the agent heard anyone (seeded per agent and round)

  proposed_i = y_i + social pull + household + noise
  y_i(t)     = herding control: Friedkin-Johnsen anchoring (lambda 0.4) to y0, at most 1 point per round

Sharing: p = (0.75 if online daily else 0.4) x (0.7 + 0.3 |y - 3| / 2): strong opinions are shared more.
Every constant is an assumption (status "assumption") until calibrated.
"""
from services.simulation.behavior.model import clamp
from services.simulation.rng import stream

LAMBDA = 0.4
MAX_STEP = 1
NEG_BIAS = 1.25
REPEAT_DECAY = 0.5
PRIOR_RESIST = 0.3
HOUSEHOLD_W = 0.2
WOM_NOISE = 0.3
SOCIAL_MODEL_VERSION = f"social-2.0 (fj-anchor-{LAMBDA}-step{MAX_STEP}, exposure, trust, repeat-decay, household)"
CONSTANTS = {"lambda": LAMBDA, "max_step": MAX_STEP, "negativity_bias": NEG_BIAS, "repeat_decay": REPEAT_DECAY,
             "prior_resistance": PRIOR_RESIST, "household_weight": HOUSEHOLD_W, "wom_noise_sd": WOM_NOISE,
             "status": "assumption"}


def share_probability(p, intent):
    return (0.75 if p["online_daily"] else 0.4) * (0.7 + 0.3 * abs(intent - 3) / 2)


def exposure_probability(weight):
    return min(1.0, 0.3 + 0.7 * weight)


def herding_control(initial_intent, prev_intent, proposed):
    anchored = LAMBDA * initial_intent + (1 - LAMBDA) * proposed
    step = max(-MAX_STEP, min(MAX_STEP, round(anchored) - prev_intent))
    return int(min(5, max(1, prev_intent + step)))


def susceptibility(p, initial_intent, base):
    return base * (1 - PRIOR_RESIST * abs(initial_intent - 3) / 2)


def household_weight(p):
    return HOUSEHOLD_W * min(max(p["hh_size"] - 1, 0), 4) / 4


def carries_information(r):
    """An offline neighbour's 'I don't use apps' says nothing about the offer itself."""
    return r.get("objection") != "no_internet"


def update(p, t, me, y0, prev, graph, heard_count, trust_propensity, base_susceptibility, fundamental, seed):
    """One agent, one round. Returns the new intent and every term that produced it."""
    rng = stream(seed, "exposure", p["id"], t)
    exposures = []
    for e in graph.in_edges[p["id"]]:
        draw = rng.random()  # drawn for every tie, so the same ties are heard in every scenario
        j = prev[e["source"]]
        if j["shares_with_friends"] and carries_information(j) and draw < exposure_probability(e["weight"]):
            before = heard_count.get((p["id"], e["source"]), 0)
            tau = e["weight"] * (0.5 + trust_propensity) / (1 + REPEAT_DECAY * before)
            if j["intent"] < me["intent"]:
                tau *= NEG_BIAS
            exposures.append({"source": e["source"], "type": e["type"], "intent": j["intent"], "tau": tau})
    for x in exposures:
        heard_count[(p["id"], x["source"])] = heard_count.get((p["id"], x["source"]), 0) + 1
    y = me["intent"]
    sigma = susceptibility(p, y0, base_susceptibility)
    if exposures:
        m = sum(x["tau"] * x["intent"] for x in exposures) / sum(x["tau"] for x in exposures)
        social = sigma * (m - y)
        noise = stream(seed, "wom", p["id"], t).gauss(0, WOM_NOISE)
    else:
        m, social, noise = None, 0.0, 0.0
    h = household_weight(p)
    household = h * (fundamental - y)
    proposed = y + social + household + noise
    intent = herding_control(y0, y, proposed)
    direction = (intent > y) - (intent < y)
    movers = sorted([x for x in exposures if (x["intent"] - y) * direction > 0],
                    key=lambda x: (-x["tau"] * abs(x["intent"] - y), x["source"])) if direction else []
    if not direction:
        cause = None
    elif movers and social * direction > 0 and abs(social) >= abs(household):
        cause = "word of mouth from " + ", ".join(x["source"] for x in movers[:3])
    elif household * direction > 0:
        cause = "household discussion: pulled toward the evaluation implied by household facts"
    elif (y0 - y) * direction > 0:
        cause = "pulled back toward its own first reaction (anchoring)"
    else:
        cause = "individual reconsideration (model noise), no one it heard pushed this way"
    anchored = LAMBDA * y0 + (1 - LAMBDA) * proposed
    return {"intent": intent, "proposed": proposed, "direction": direction, "cause": cause,
            "movers": movers if cause and cause.startswith("word of mouth") else [],
            "exposures": exposures, "signal": m, "social_pull": social, "household_pull": household,
            "noise": noise, "susceptibility": sigma, "sentiment": clamp((anchored - 3) / 2, -1.0, 1.0)}
