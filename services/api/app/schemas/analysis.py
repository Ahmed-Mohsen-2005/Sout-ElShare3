"""Analysis outputs, the four separate measures and the Decision Evidence Graph
(blueprint 2.3 principle 3, 5.4, 7.7, 14.1; tasks M3-03, M3-07, M3-09).
"""
from typing import Literal, Optional

from pydantic import Field, model_validator

from .common import ConfidenceAssessment, EvidenceStatus, Id, Interval, ProvenancedValue, Schema, Stability


class AnalysisResult(Schema):
    """One stored metric. Every chart value is one of these, with its interval and method."""
    id: Id
    run_id: Id
    scenario_id: Optional[Id] = None
    metric_name: str = Field(description="e.g. 'stated_intent_pct', 'median_wtp_egp', 'accept_pct@10'")
    segment_key: str = Field("all", description="'all' or 'Dimension=Value', e.g. 'Area=Urban'")
    metric_value: Optional[float] = None
    unit: Literal["pct", "egp", "score", "count"] = "pct"
    n: int = Field(ge=0, description="Agents behind the value")
    uncertainty: Optional[Interval] = None
    method: str
    status: EvidenceStatus = "derived"


class Measures(Schema):
    """Interest, stated intent, modelled conversion and actual purchases are different things; never merge them."""
    interest_pct: ProvenancedValue
    stated_intent_pct: ProvenancedValue
    modelled_conversion_pct: ProvenancedValue
    actual_purchases: ProvenancedValue

    @model_validator(mode="after")
    def _honest(self):
        if self.modelled_conversion_pct.status not in ("assumption", "derived"):
            raise ValueError("modelled conversion is a model output: status must be 'assumption' or 'derived'")
        if (self.actual_purchases.value is None) != (self.actual_purchases.status == "missing"):
            raise ValueError("actual purchases come only from real outcome data: null value <=> status 'missing'")
        return self


class ScenarioResult(Schema):
    """Headline result for one scenario of a run."""
    scenario_id: Id
    n: int = Field(ge=0)
    measures: Measures
    stated_intent_interval: Optional[Interval] = None
    stability: Optional[Stability] = None
    confidence: ConfidenceAssessment


EvidenceNodeKind = Literal["business_question", "scenario", "population", "data_source", "segment", "persona",
                           "reaction", "social_change", "model_output", "stability", "validation", "assumption",
                           "recommendation"]


class EvidenceNode(Schema):
    id: Id
    kind: EvidenceNodeKind
    label: str
    ref: Optional[Id] = Field(None, description="Id of the stored object this node points to")
    status: Optional[EvidenceStatus] = None


class EvidenceEdge(Schema):
    source: Id
    target: Id
    relation: Literal["supports", "contradicts", "derived_from", "uses", "tested_in"]


class Recommendation(Schema):
    id: Id
    text: str = Field(description="Written from structured results only")
    confidence: ConfidenceAssessment
    evidence_node_id: Id


class EvidenceGraph(Schema):
    """GET /api/v1/runs/{run_id}/evidence: answers 'why this recommendation, and how reliable is it?'"""
    run_id: Id
    nodes: list[EvidenceNode]
    edges: list[EvidenceEdge]
    recommendations: list[Recommendation] = []
