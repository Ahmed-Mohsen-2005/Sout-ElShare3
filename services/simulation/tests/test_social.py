"""M3-05 / M3-10: social graph rules and the explicit opinion update rule."""
import asyncio

import pytest

from services.api.app import schemas as S
from services.simulation.consumers.contract import opinion_state
from services.simulation.simulate import run_variant
from services.simulation.social import dynamics as D
from services.simulation.social.graph import LEADER_SHARE, TYPE_WEIGHT, Graph, edge_records, similarity, tie_type
from services.simulation.tests.conftest import make_brief


def P(pid, age=30, gov="cairo", urban=True, q=3, internet=True, online=True, hh=1, news="سوشيال ميديا", friends=None):
    p = {"id": pid, "name": f"اسم {pid}", "gender": "male", "age": age, "gov": gov, "urban": urban, "quintile": q,
         "internet": internet, "online_daily": online, "hh_size": hh, "news": news}
    if friends is not None:
        p["friends"] = friends
    return p


def R(intent, share=True, objection="price_too_high"):
    return {"intent": intent, "shares_with_friends": share, "objection": objection}


def test_tie_types_follow_the_documented_rules():
    a = P("a", age=30)
    assert tie_type(a, P("b", age=55)) == "community"                     # same place, different age group
    assert tie_type(a, P("b", age=33, gov="giza")) == "friend"            # same area type, similar age
    assert tie_type(a, P("b", age=60, gov="giza", urban=False)) == "interest"
    assert tie_type(a, P("b", age=60, gov="giza", urban=False, news="التليفزيون")) == "acquaintance"
    assert similarity(a, a) == 1.0 and similarity(a, P("b", 70, "aswan", False, 5, False, False)) == 0.0


def test_graph_from_population_friends_is_directed_typed_and_weighted(people):
    g = Graph(people, seed=1)
    ids = {p["id"] for p in people}
    assert g.pairs and all(a in ids and b in ids for a, b in g.pairs)
    assert len(g.edges) == 2 * len(g.pairs)
    assert len(g.leaders) == round(LEADER_SHARE * len(people))
    for e in g.edges:
        expect = TYPE_WEIGHT[e["base_type"]] * (0.5 + 0.5 * e["similarity"]) * (1.5 if e["source"] in g.leaders else 1)
        assert e["weight"] == pytest.approx(expect, abs=0.01)
        assert (e["type"] == "influence") == (e["source"] in g.leaders)
    recs = edge_records("run-1", g)
    for r in recs:
        S.SocialEdge.model_validate(r)
    assert {r["relationship_type"] for r in recs} <= {"friend", "community", "interest", "influence"}
    assert g.summary()["status"] == "assumption"


def test_graph_ignores_ties_outside_the_population_and_generates_when_missing(people):
    sub = people[:15]
    g = Graph(sub)
    assert all(a in g.by_id and b in g.by_id for a, b in g.pairs)
    tiny = [P("a"), P("b"), P("c")]
    g2 = Graph(tiny, seed=3)  # no friends lists: generated, and terminates on tiny populations
    assert g2.pairs and "generated" in g2.source
    assert Graph(tiny, seed=3).pairs == g2.pairs


def _line(intents, me_intent, y0, hh=1, w_age=30):
    """Agent 'x' hears every agent in `intents` through a strong friend tie."""
    others = [P(f"n{i}", age=w_age) for i in range(len(intents))]
    x = P("x", age=w_age, hh=hh, friends=[o["id"] for o in others])
    for o in others:
        o["friends"] = ["x"]
    g = Graph([x] + others)
    prev = {"x": R(me_intent), **{o["id"]: R(i) for o, i in zip(others, intents)}}
    return x, g, prev


def test_update_moves_at_most_one_point_toward_what_was_heard():
    x, g, prev = _line([5, 5, 5], me_intent=2, y0=2)
    out = D.update(x, 1, prev["x"], 2, prev, g, {}, 0.6, 0.6, 2.0, seed=1)
    assert out["exposures"] and out["intent"] == 3 and out["direction"] == 1
    assert out["cause"].startswith("word of mouth") and {m["source"] for m in out["movers"]} <= {"n0", "n1", "n2"}
    assert out["social_pull"] > 0 and -1 <= out["sentiment"] <= 1


def test_no_exposure_no_household_means_no_change():
    x, g, prev = _line([5], me_intent=3, y0=3)
    prev["n0"]["shares_with_friends"] = False
    out = D.update(x, 1, prev["x"], 3, prev, g, {}, 0.6, 0.6, 3.0, seed=1)
    assert out["intent"] == 3 and out["cause"] is None and out["noise"] == 0.0


def test_anchoring_pulls_back_toward_the_first_reaction():
    x, g, prev = _line([4], me_intent=4, y0=2)
    prev["n0"]["shares_with_friends"] = False
    out = D.update(x, 2, prev["x"], 2, prev, g, {}, 0.6, 0.6, 4.0, seed=1)
    assert out["intent"] == 3 and "anchoring" in out["cause"]


def test_negativity_bias_repeat_decay_household_and_offline_neighbours():
    x, g, prev = _line([5, 1], me_intent=3, y0=3)
    heard = {}
    a = D.update(x, 1, prev["x"], 3, prev, g, heard, 0.6, 0.6, 3.0, seed=4)
    if len(a["exposures"]) == 2:
        assert a["signal"] < 3  # equal ties, one positive and one negative: the negative one weighs more
    b = D.update(x, 2, prev["x"], 3, prev, g, heard, 0.6, 0.6, 3.0, seed=4)
    for e1 in a["exposures"]:
        e2 = next((e for e in b["exposures"] if e["source"] == e1["source"]), None)
        if e2:
            assert e2["tau"] < e1["tau"]  # heard again: less weight
    big, g2, prev2 = _line([3], me_intent=3, y0=3, hh=5)
    assert D.update(big, 1, prev2["x"], 3, prev2, g2, {}, 0.6, 0.6, 5.0, seed=1)["household_pull"] == pytest.approx(0.4)
    prev["n0"]["objection"] = "no_internet"
    c = D.update(x, 1, prev["x"], 3, prev, g, {}, 0.6, 0.6, 3.0, seed=4)
    assert all(e["source"] != "n0" for e in c["exposures"])


def test_same_ties_are_heard_in_every_scenario():
    x, g, prev = _line([5, 4, 1, 2], me_intent=3, y0=3)
    other = {k: {**v, "intent": 1 if k != "x" else 3} for k, v in prev.items()}
    a = D.update(x, 1, prev["x"], 3, prev, g, {}, 0.6, 0.6, 3.0, seed=9)
    b = D.update(x, 1, other["x"], 3, other, g, {}, 0.6, 0.6, 3.0, seed=9)
    assert [e["source"] for e in a["exposures"]] == [e["source"] for e in b["exposures"]]


def test_probabilities_and_susceptibility():
    assert D.exposure_probability(0.0) == pytest.approx(0.3) and D.exposure_probability(2) == 1.0
    assert D.share_probability(P("a"), 5) > D.share_probability(P("a"), 3) > D.share_probability(P("a", online=False), 3)
    assert D.susceptibility(P("a"), 5, 0.6) < D.susceptibility(P("a"), 3, 0.6) == 0.6
    assert D.herding_control(2, 2, 5) == 3 and D.herding_control(5, 5, 1) == 4


def test_engine_runs_the_rule_and_records_every_change(people):
    v = asyncio.run(run_variant(people, make_brief(reference_price=9), 3, "rules", seed=7))
    assert v["social_graph"]["status"] == "assumption" and v["social_graph"]["edges"]
    assert v["versions"]["social_model"].startswith("social-2.0")
    changed = 0
    for t in range(1, 4):
        for pid, r in v["rounds"][t].items():
            prev = v["rounds"][t - 1][pid]
            o = S.OpinionState.model_validate(opinion_state("run", "S0", t, r, prev))
            assert -1 <= o.sentiment <= 1 and o.awareness == 1.0
            if o.changed:
                changed += 1
                assert r["state"]["change_reason"] == o.change_reason
                assert bool(r["influenced_by"]) == o.change_reason.startswith("word of mouth")
    assert changed > 0
