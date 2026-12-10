"""Task M3-09: Decision Evidence Graph data."""
import asyncio
import re

import pytest

from services.analytics.evidence import evidence_graph, why
from services.api.app import schemas as S
from services.population.data_sources import run_data
from services.simulation.scenarios.engine import build_briefs, run_scenarios
from services.simulation.tests.test_scenarios import BASE, CTX


@pytest.fixture(scope="module")
def graph(people):
    briefs = build_briefs(BASE, [{"name": "10 EGP"}, {"name": "6 EGP", "offer": {"price": 6}, "types": ["price_change"]},
                                 {"name": "14 EGP", "offer": {"price": 14}, "types": ["price_change"]}], CTX)
    res = asyncio.run(run_scenarios(people, briefs, rounds=2, repeats=2, assumptions={"unit_cost": 4}))
    ctx = {"business_question": "Which price should we launch at?", "population_label": f"{len(people)} simulated personas, Egypt",
           "data_provenance": run_data("egypt", "mix", "food", people)}
    return evidence_graph("run-1", people, res, ctx), res


def test_graph_validates_and_is_connected(graph):
    g, _ = graph
    S.EvidenceGraph.model_validate(g)
    ids = {n["id"] for n in g["nodes"]}
    assert len(ids) == len(g["nodes"])
    for e in g["edges"]:
        assert e["source"] in ids and e["target"] in ids, e


def test_graph_covers_every_evidence_kind_of_blueprint_5_4(graph):
    g, _ = graph
    kinds = {n["kind"] for n in g["nodes"]}
    assert {"business_question", "scenario", "population", "data_source", "segment", "persona", "reaction",
            "social_change", "model_output", "stability", "validation", "assumption", "recommendation"} <= kinds
    val = [n for n in g["nodes"] if n["kind"] == "validation"]
    assert val and all(n["status"] == "missing" for n in val)  # no validation evidence is invented


def test_every_recommendation_has_its_node_and_evidence(graph):
    g, _ = graph
    nodes = {n["id"]: n for n in g["nodes"]}
    assert len(g["recommendations"]) >= 3
    for r in g["recommendations"]:
        n = nodes[r["evidence_node_id"]]
        assert n["kind"] == "recommendation" and n["label"] == r["text"]
        sub = why(g, r["id"])
        kinds = {x["kind"] for x in sub["nodes"]}
        assert "validation" in kinds and len(sub["nodes"]) >= 3
        assert any(e["target"] == r["evidence_node_id"] and e["relation"] in ("supports", "contradicts") for e in sub["edges"])


def test_recommendation_numbers_come_from_linked_nodes(graph):
    """Text cannot disagree with the structured result: each number in it appears on a node it links to."""
    g, _ = graph
    num = re.compile(r"[-+]?\d+(?:\.\d+)?")
    for r in g["recommendations"]:
        sub = why(g, r["id"])
        evidence = " ".join(n["label"] for n in sub["nodes"] if n["id"] != r["evidence_node_id"])
        allowed = set(num.findall(evidence)) | {"95"}
        names = " ".join(n["label"] for n in g["nodes"] if n["kind"] == "scenario")
        for x in num.findall(r["text"]):
            assert x in allowed or x.lstrip("+") in allowed or x in names, (x, r["text"])


def test_top_recommendation_matches_the_comparison(graph):
    g, res = graph
    top = res["comparison"]["top_scenario"]
    name = next(v["brief"]["scenario_name"] for v in res["variants"] if v["brief"]["scenario_id"] == top)
    assert f"'{name}'" in g["recommendations"][0]["text"]
    for r, row in zip(g["recommendations"][1:], [x for x in res["comparison"]["rows"] if x.get("vs_baseline")]):
        d = row["vs_baseline"]
        assert (("No clear difference" in r["text"]) == (not d["clear"]))


def test_personas_are_labelled_simulated(graph):
    g, _ = graph
    for n in g["nodes"]:
        if n["kind"] in ("persona", "reaction"):
            assert n["label"].startswith("Simulated")


def test_graph_is_deterministic(graph, people):
    g, res = graph
    again = evidence_graph("run-1", people, res, {"business_question": "Which price should we launch at?",
                                                  "population_label": f"{len(people)} simulated personas, Egypt",
                                                  "data_provenance": run_data("egypt", "mix", "food", people)})
    assert again == g
