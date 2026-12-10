"""M3-06 / M3-10: social outputs computed from stored rounds and the modelled graph."""
import asyncio
import json
from pathlib import Path

import pytest

from services.analytics.analysis import summarize
from services.api.app import schemas as S
from services.simulation.simulate import run_variant
from services.simulation.social import metrics as X
from services.simulation.tests.conftest import make_brief

ROOT = Path(__file__).resolve().parents[3]


def E(a, b, w=1.0):
    return [{"source": a, "target": b, "weight": w}, {"source": b, "target": a, "weight": w}]


def test_centralities_on_known_graphs():
    star = sum((E("hub", x) for x in "abcd"), [])
    eig = X.eigenvector_centrality(["hub", *"abcd"], star)
    assert eig["hub"] == 1.0 and all(eig[x] < 1 for x in "abcd")
    path = X.betweenness(["a", "b", "c"], [("a", "b"), ("b", "c")])
    assert path == {"a": 0.0, "b": 1.0, "c": 0.0}
    bt = X.betweenness(["hub", *"abcd"], [("hub", x) for x in "abcd"])
    assert bt["hub"] == 1.0 and bt["a"] == 0.0


def test_communities_split_two_cliques_joined_by_a_weak_tie():
    left, right = ["a", "b", "c", "d"], ["w", "x", "y", "z"]
    edges = [e for g in (left, right) for i, u in enumerate(g) for v in g[i + 1:] for e in E(u, v)] + E("d", "w", 0.1)
    c = X.communities(left + right, edges, seed=2)
    assert len({c[v] for v in left}) == 1 and len({c[v] for v in right}) == 1 and c["a"] != c["z"]


def _r(intent, by=()):
    return {"intent": intent, "decision": "interested" if intent >= 4 else "maybe" if intent == 3 else "no",
            "influenced_by": list(by), "state": {}}


def test_propagation_paths_follow_influence_across_rounds():
    rounds = [{"k": _r(5), "j": _r(2), "i": _r(2)},
              {"k": _r(5), "j": _r(3, ["k"]), "i": _r(2)},
              {"k": _r(5), "j": _r(3), "i": _r(3, ["j"])}]
    paths = X.propagation_paths(rounds)
    assert paths[0]["path"] == ["k", "j", "i"] and paths[0]["length"] == 2 and paths[0]["direction"] == "up"
    assert X._downstream_reach(rounds) == {"k": 2, "j": 1}


def test_polarization_disagreement_and_flip_flops():
    ids = ["a", "b", "c", "d"]
    split = {"a": _r(1), "b": _r(1), "c": _r(5), "d": _r(5)}
    assert X._polarization(split, ids) == 1.0
    assert X._polarization({i: _r(3) for i in ids}, ids) == 0.0
    assert X._disagreement(split, [("a", "c"), ("a", "b")]) == 2.0
    rounds = [{"a": _r(2)}, {"a": _r(3)}, {"a": _r(2)}]
    assert X._flipped(rounds, "a") and not X._flipped([{"a": _r(2)}, {"a": _r(3)}, {"a": _r(4)}], "a")
    assert X.cause_kind("word of mouth from A-001") == "word_of_mouth" and X.cause_kind(None) == "unrecorded"


@pytest.fixture(scope="module")
def run(people):
    return asyncio.run(run_variant(people, make_brief(reference_price=9), 3, "rules", seed=7))


def test_social_outputs_cover_every_required_output(people, run):
    out = X.social_outputs(people, run, seed=7)
    n = len(people)
    assert out["graph_status"] == "assumption" and len(out["per_round"]) == 4
    changes = sum(r["changed"] for r in out["per_round"])
    assert sum(out["opinion_change"]["causes"].values()) == changes
    assert sum(c["n"] for c in out["communities"]) == n
    assert out["word_of_mouth"]["positive"] + out["word_of_mouth"]["negative"] > 0
    st = out["stability"]
    assert 0 <= st["stable_pct"] <= 100 and st["stable_pct"] + st["changed_once_pct"] <= 100.0001
    nodes = out["influential_nodes"]
    assert nodes == sorted(nodes, key=lambda x: (-x["mentions"], -x["reach"], -x["eigenvector"], x["persona_id"]))
    assert 0 <= out["polarization"]["final"] <= 1
    for p in out["propagation_paths"]:
        assert all(a in run["rounds"][0] for a in p["path"])


def test_records_and_round_stats_validate_against_the_shared_schemas(people, run):
    rec = X.social_records("run-1", "S0", people, run)
    for e in rec["edges"]:
        S.SocialEdge.model_validate(e)
    for o in rec["opinion_states"]:
        S.OpinionState.model_validate(o)
    assert len(rec["opinion_states"]) == 4 * len(people)
    for r in X.round_stats("S0", run):
        S.RoundStat.model_validate(r)
    frames = X.replay(people, run)
    assert len(frames) == 4 and frames[0]["active_ties"] == []
    assert all(t["target"] in run["rounds"][0] for f in frames for t in f["active_ties"])


def test_summary_includes_social_and_old_runs_still_summarize():
    demo = json.loads((ROOT / "services" / "api" / "demo_run.json").read_text(encoding="utf-8"))
    v = demo["variants"][0]
    sm = summarize(demo["personas"], {"rounds": v["rounds"], "herding": v["summary"]["herding"]}, v["brief"])
    assert sm["social"]["per_round"][0]["round"] == 0 and sm["social"]["communities"]
