"""The orchestrator pipeline as a LangGraph graph (task M1-16, blueprint 9.2, 12.3). Same node functions as the
plain driver in pipeline.py; the graph adds explicit, inspectable edges:

    START -> brief -> study_design -> user_approval --(approved)--> simulation --(run ok)--> statistical_analysis
          -> trust_checks -> decision_report -> END
    START (resume) -> user_approval;  user_approval --(not approved)--> END;  simulation --(failed)--> END
"""
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from .pipeline import (node_brief, node_decision_report, node_simulation, node_statistical_analysis,
                       node_study_design, node_trust_checks, node_user_approval)


class Context(TypedDict, total=False):
    db: Any
    text: str
    title: Any
    use_llm: bool
    max_n: int
    body: Any
    study_id: str
    study_brief: Any
    state: Any
    approved: bool
    run_id: str
    run_ok: bool
    trust_review: Any  # the Trust Agent review of the report (issue #77), passed to decision_report


NODES = [("brief", node_brief), ("study_design", node_study_design), ("user_approval", node_user_approval),
         ("simulation", node_simulation), ("statistical_analysis", node_statistical_analysis),
         ("trust_checks", node_trust_checks), ("decision_report", node_decision_report)]


def build():
    g = StateGraph(Context)
    for name, fn in NODES:
        g.add_node(name, fn)
    g.add_conditional_edges(START, lambda c: "user_approval" if c.get("study_id") else "brief", ["brief", "user_approval"])
    g.add_edge("brief", "study_design")
    g.add_edge("study_design", "user_approval")
    g.add_conditional_edges("user_approval", lambda c: "simulation" if c.get("approved") else END, ["simulation", END])
    g.add_conditional_edges("simulation", lambda c: "statistical_analysis" if c.get("run_ok") else END,
                            ["statistical_analysis", END])
    g.add_edge("statistical_analysis", "trust_checks")
    g.add_edge("trust_checks", "decision_report")
    g.add_edge("decision_report", END)
    return g.compile()


_graph = None


def graph():
    global _graph
    if _graph is None:
        _graph = build()
    return _graph


async def run_graph(ctx: dict) -> dict:
    return await graph().ainvoke(ctx)
