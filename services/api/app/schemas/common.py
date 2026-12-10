"""Building blocks shared by every entity: provenance, intervals, versions, cost, confidence.

Product rules these types enforce (blueprint 2.3, 24; CLAUDE.md):
- every number shown to a user carries a status (published / derived / assumption, or missing) and a source;
- missing data is a value with status "missing", never a silent zero;
- confidence labels come from a rubric (points + reasons), never set by hand.
"""
from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.0.0"

Id = str
Scalar = Union[str, int, float, bool]

# published: copied from a published table · derived: computed by us from published numbers ·
# assumption: our modelling choice, not data · missing: no data (shown, never hidden)
EvidenceStatus = Literal["published", "derived", "assumption", "missing"]
ConfidenceLabel = Literal["higher", "moderate", "low"]
Currency = Literal["EGP"]
PriceUnit = Literal["per_purchase", "per_month", "one_time"]
Channel = Literal["online", "delivery", "store", "any"]
Area = Literal["mix", "urban", "rural"]
Engine = Literal["llm", "rules"]


class Schema(BaseModel):
    """Base for every v1 contract: unknown fields are rejected so typos fail loudly."""
    model_config = ConfigDict(extra="forbid")


class Provenance(Schema):
    status: EvidenceStatus
    source: str = Field(description="Dataset, table or 'our modelling choice'; required for every number")
    url: Optional[str] = None
    method: Optional[str] = Field(None, description="Formula or rule for derived values and assumptions")


class ProvenancedValue(Schema):
    """A value plus where it came from. Used for measures, assumptions and run data rows."""
    value: Optional[Scalar] = Field(description="null only when status is 'missing'")
    status: EvidenceStatus
    method: str
    source: Optional[str] = None


class Interval(Schema):
    lower: float
    upper: float
    level: float = Field(0.95, gt=0, lt=1)
    method: str = Field("bootstrap", description="e.g. 'bootstrap, 500 resamples'")


class Stability(Schema):
    """Spread of a headline metric across repeated runs (same population, different behavioural seeds)."""
    runs: int = Field(ge=1)
    values: list[float]
    mean: float
    sd: float = Field(ge=0)
    min: float
    max: float


class ConfidenceAssessment(Schema):
    """Output of the confidence rubric (docs/methodology/confidence.md). Labels are computed, never hard-coded."""
    label: ConfidenceLabel
    points: int
    reasons: list[str] = Field(description="'+ ...' for checks passed, '- ...' for checks failed")
    rubric: str = Field(description="Rubric version, e.g. 'v1'")
    # Added while merging M2-13: the rubric now shows its working - the points available, each
    # check with its verdict, the level that was scored, and any ceiling the evidence puts on the
    # label. This model forbids extra keys, so no run could be stored without them. Additive and
    # optional. Flagged for M1's review; M2 does not own this folder (CLAUDE.md).
    of: Optional[int] = Field(None, description="Points available, so `points` reads as a fraction")
    level: Optional[str] = Field(None, description="What was scored: 'scenario', 'segment' or 'question'")
    checks: Optional[dict] = Field(None, description="Each rubric check: whether it passed, and why")
    ceiling: Optional[dict] = Field(None, description="Cap the evidence puts on the label, with its reason")


class RunVersions(Schema):
    """Everything needed to replay a run (blueprint 14.2, principle 5). Field names match the legacy run payload."""
    app: str
    dataset: Optional[str] = Field(None, description="Version or checksum of data/processed inputs")
    sampling_method: Optional[str] = None
    persona_schema: str
    behavioral_model: str
    social_model: str
    llm_provider: Optional[str] = None
    llm_model: Optional[str] = None
    prompt_template: Optional[str] = None
    scenario: Optional[str] = None
    analysis_code: Optional[str] = None
    confidence_rubric: Optional[str] = None
    seed: int
    repeats: int = Field(1, ge=1)


class CostMetadata(Schema):
    """Per-run LLM usage (M1-10). Zero calls on the rules engine."""
    llm_calls: int = Field(0, ge=0)
    llm_fallbacks: int = Field(0, ge=0, description="Calls that failed and fell back to the rules engine")
    input_tokens: int = Field(0, ge=0)
    output_tokens: int = Field(0, ge=0)
    cost_usd: Optional[float] = Field(None, ge=0, description="null until computed from the provider price table")
    latency_ms_total: Optional[float] = Field(None, ge=0)
    first_error: Optional[str] = None
