"""Creative comparison API (issue #79, blueprint 7.6, 8.9): compare 2 to 6 ad creatives on one simulated population.

Scores come from a fixed rubric (status "assumption") and from the behaviour model; an LLM, when used, only writes
observations. Every result is simulated and labelled so.
"""
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import Field, model_validator

from .common import Id, Schema
from .scenario import Offer
from .simulation import RunError
from .study import AudienceFilters, GuardrailResult


class CreativeInput(Schema):
    id: Optional[str] = Field(None, pattern=r"^[A-Za-z0-9_-]{1,40}$", description="Client id; default C1..C6")
    name: str = Field(min_length=1, max_length=80)
    message: str = Field("", max_length=2000)
    slogan: Optional[str] = Field(None, max_length=200)
    brand_name: Optional[str] = Field(None, max_length=80)
    product_description: Optional[str] = Field(None, max_length=500)
    image_upload_id: Optional[str] = Field(None, description="id from POST /api/v1/uploads; read only by the LLM engine")
    storyboard: Optional[list[dict[str, Any]]] = Field(None, description="Scenes {text, voiceover, visual, duration_s}; 1-20")

    @model_validator(mode="after")
    def _has_content(self):
        if not (self.message.strip() or (self.slogan or "").strip() or self.storyboard):
            raise ValueError(f"creative '{self.name}' needs a message, a slogan or a storyboard")
        return self


class CreativeCompareRequest(Schema):
    offer: Offer = Field(description="Same v1 Offer as scenarios: product, category, price, unit, channel, ...")
    audience: AudienceFilters = AudienceFilters()
    sample_size: int = Field(50, ge=5)
    creatives: list[CreativeInput] = Field(min_length=2, max_length=6, description="First = baseline")
    engine: Literal["auto", "rules", "llm"] = Field("auto", description="Assessment engine (observations); the "
                                                                        "simulation is always the rules behaviour model")
    rounds: int = Field(2, ge=0, le=5)
    repeats: int = Field(2, ge=1, le=10)
    exposures: int = Field(1, ge=1, le=8)
    seed: int = 7
    study_id: Optional[Id] = Field(None, description="Optional link for history; must be visible to the caller")

    @model_validator(mode="after")
    def _unique_ids(self):
        ids = [c.id or f"C{i + 1}" for i, c in enumerate(self.creatives)]
        if len(set(ids)) != len(ids):
            raise ValueError(f"creative ids must be unique (got {ids})")
        return self


class CreativeDimensions(Schema):
    """0-1 scores from a fixed rubric; status "assumption"."""
    clarity: float = Field(ge=0, le=1)
    comprehension: float = Field(ge=0, le=1)
    language_ambiguity: float = Field(ge=0, le=1)
    relevance: float = Field(ge=0, le=1)
    credibility: float = Field(ge=0, le=1)
    emotional_appeal: float = Field(ge=0, le=1)
    differentiation: float = Field(ge=0, le=1)
    purchase_motivation: float = Field(ge=0, le=1)
    memorability_proxy: float = Field(ge=0, le=1, description="A model proxy, never a measured memory result")


class CreativeSegmentRow(Schema):
    segment: str
    n: int
    stated_intent_pct: float
    ci: list[float]
    comprehension: float
    supported: bool = Field(description="n >= 10")


class CreativeVsBaseline(Schema):
    diff_pts: float
    lower_pts: float
    upper_pts: float
    method: str
    repeat_diffs_pts: list[float]
    consistent_direction_pct: int
    clear: bool


class CreativeRow(Schema):
    creative_id: str = Field(description="The request id (C1.. by default)")
    scenario_id: str = Field(description="Engine scenario id S0..S5")
    name: str
    dimensions: CreativeDimensions
    dimensions_status: Literal["assumption"] = "assumption"
    stated_intent_pct: float = Field(description="Simulated stated intent (intent >= 4), derived")
    ci: list[float] = Field(description="95% bootstrap interval of stated intent")
    interest_pct: float = Field(description="Interest, kept separate from stated intent")
    rank: int
    vs_baseline: Optional[CreativeVsBaseline] = Field(None, description="null for the baseline")
    top_objection: Optional[str] = None
    confusing_phrases: list[dict[str, str]] = Field(description="{phrase, why}")
    interpretations: dict[str, list[str]] = Field(description="{positive: [...], negative: [...]}")
    suggestions: list[dict[str, Optional[str]]] = Field(description="{original, suggested, reason}")
    method_key: Literal["heuristic", "llm_observations+rubric"]
    limitations: list[str]
    fatigue_curve: list[dict[str, float]] = Field(description="{exposures, retained}")
    confidence: dict[str, Any] = Field(description="Confidence rubric output: label, points, of, rubric, checks, ...")
    segments: dict[str, list[CreativeSegmentRow]]


class CreativeComparison(Schema):
    creatives: list[CreativeRow]
    best: str = Field(description="creative_id of rank 1")
    clear_difference: bool
    summary: str
    segment_differences: dict[str, list[dict[str, Any]]]
    exposures: int
    comparison: dict[str, Any]
    versions: dict[str, Any]
    status: Literal["simulated"] = "simulated"
    method: str
    limitations: list[str]
    sample_size: int
    seed: int


class CreativeJob(Schema):
    id: Id = Field(description='"cr-<12 hex>"')
    status: Literal["queued", "running", "completed", "failed"]
    request: CreativeCompareRequest = Field(description="As stored: image upload ids only, never image bytes")
    engine_used: Optional[Literal["rules", "llm"]] = None
    guardrail: GuardrailResult = Field(description="allow | flag (block never creates a job)")
    result: Optional[CreativeComparison] = None
    error: Optional[RunError] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    simulated: Literal[True] = True
