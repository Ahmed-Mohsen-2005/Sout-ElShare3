"""Runs, per-agent reactions, opinion states, the social graph and progress events
(blueprint 7.4, 7.5, 9.4, 14.1; tasks M1-05, M3-01, M3-05, M3-06).

Rule (blueprint 10.1 layer 6, CLAUDE.md): numbers in `StructuredResponse` come from the behavioural model;
an LLM writes `generated_explanation` only and must not change a computed number.
"""
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import Field

from .common import CostMetadata, Currency, Engine, Id, PriceUnit, RunVersions, Schema

RunStatus = Literal["queued", "running", "paused", "completed", "failed", "cancelled"]
Decision = Literal["interested", "maybe", "no"]
Objection = Literal["price_too_high", "cheaper_alternative", "tight_budget", "no_internet",
                    "not_relevant", "trust_quality", "access", "none"]
RelationshipType = Literal["household", "friend", "community", "interest", "influence"]
Score01 = Optional[float]


class RunError(Schema):
    type: str
    message: str
    retryable: bool = True


class SimulationRun(Schema):
    id: Id
    study_id: Optional[Id] = None
    audience_id: Optional[Id] = None
    scenario_ids: list[Id] = Field(description="All scenarios share this run's population and seeds")
    status: RunStatus = "queued"
    engine: Engine
    sample_size: int = Field(ge=5)
    rounds: int = Field(3, ge=0, le=5)
    seed: int
    repeats: int = Field(1, ge=1)
    versions: RunVersions
    cost: CostMetadata = Field(default_factory=CostMetadata)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[RunError] = None
    simulated: Literal[True] = True  # every output of a run is simulated, never real consumer data


class WillingnessToPay(Schema):
    """Never a precise estimate from an LLM statement alone (10.2): method and calibration are mandatory."""
    value: float = Field(ge=0)
    currency: Currency = "EGP"
    unit: PriceUnit = "per_purchase"
    confidence: Literal["low", "medium", "high"] = "low"
    method: str = Field(description="e.g. 'bisection on the rules utility' or 'LLM stated, uncalibrated'")
    evidence: list[str] = []
    calibration_status: Literal["uncalibrated", "calibrated"] = "uncalibrated"


class StructuredResponse(Schema):
    """Blueprint 9.4 reaction shape. Scores are 0-1 unless stated; null = not modelled by this engine."""
    interest_score: Score01 = Field(None, ge=0, le=1, description="null when the engine does not model interest separately from intent")
    intent: int = Field(ge=1, le=5, description="Stated purchase intent on a 1-5 scale")
    stated_purchase_intent: Decision = Field(description="interested if intent >= 4, maybe if 3, no otherwise")
    perceived_value_score: Score01 = Field(None, ge=0, le=1)
    willingness_to_pay: Optional[WillingnessToPay] = None
    perceived_quality: Score01 = Field(None, ge=0, le=1)
    trust: Score01 = Field(None, ge=0, le=1)
    comprehension: Score01 = Field(None, ge=0, le=1)
    brand_preference: Score01 = Field(None, ge=0, le=1)
    switching_likelihood: Score01 = Field(None, ge=0, le=1)
    retention_intention: Score01 = Field(None, ge=0, le=1)
    objections: list[Objection] = []
    motivations: list[str] = []
    information_needs: list[str] = []
    shares_with_friends: bool = False
    influenced_by: list[Id] = []
    evidence_status: Literal["model_generated", "rules_generated"]
    uncertainty_flags: list[str] = Field([], description="e.g. 'willingness_to_pay_not_directly_observed'")


class AgentReaction(Schema):
    id: Id
    run_id: Id
    scenario_id: Id
    persona_id: Id
    round_number: int = Field(ge=0, description="0 = first reaction, 1+ = word-of-mouth rounds")
    repeat: int = Field(0, ge=0, description="Repeated-run index (different behavioural seed)")
    structured_response: StructuredResponse
    generated_explanation: str = Field(description="Reasoning summary in Egyptian Arabic; language only, not evidence")
    explanation_engine: Engine
    evidence_flags: list[str] = Field([], description="e.g. 'rules fallback (RateLimitError)', 'herding control overruled the model'")


class OpinionState(Schema):
    id: Id
    run_id: Id
    scenario_id: Id
    persona_id: Id
    round_number: int = Field(ge=0)
    # null = not modelled by the engine that produced this state (never back-filled from intent)
    awareness: Optional[float] = Field(None, ge=0, le=1)
    sentiment: Optional[float] = Field(None, ge=-1, le=1)
    interest: Optional[float] = Field(None, ge=0, le=1)
    stated_intent: int = Field(ge=1, le=5)
    raw_intent: Optional[float] = Field(None, description="Proposed intent before herding control")
    changed: bool = False
    change_reason: Optional[str] = Field(None, description="Why the state changed (required when changed)")
    influenced_by: list[Id] = []


class SocialEdge(Schema):
    """A modelled tie, not a measured Egyptian social network (7.5)."""
    id: Id
    run_id: Id
    source_persona_id: Id
    target_persona_id: Id
    relationship_type: RelationshipType = "friend"
    influence_weight: float = Field(ge=0)
    status: Literal["assumption"] = "assumption"


RunEventType = Literal["run_started", "round_started", "agent_reacted", "round_completed", "scenario_completed",
                       "run_paused", "run_resumed", "run_completed", "run_failed", "run_cancelled", "log"]


class RunEvent(Schema):
    """One Server-Sent Event on GET /api/v1/runs/{run_id}/events (M1-05). `seq` lets a client resume."""
    run_id: Id
    seq: int = Field(ge=0)
    type: RunEventType
    scenario_id: Optional[Id] = None
    round_number: Optional[int] = Field(None, ge=0)
    persona_id: Optional[Id] = None
    payload: dict[str, Any] = {}
    created_at: datetime
