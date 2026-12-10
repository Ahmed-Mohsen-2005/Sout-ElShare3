"""Study, brief, study design and audience (blueprint 7.1, 7.2, 14.1; tasks M1-08, M1-09, M2-05)."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import Field

from .common import Area, Id, PriceUnit, ProvenancedValue, Schema

StudyStatus = Literal["draft", "designed", "approved", "running", "completed", "failed", "archived"]
RiskLevel = Literal["low", "medium", "high"]
InputLanguage = Literal["ar", "en", "franco", "mixed"]


class PriceRange(Schema):
    min: Optional[float] = Field(None, ge=0)
    max: Optional[float] = Field(None, ge=0)
    currency: Literal["EGP"] = "EGP"
    unit: PriceUnit = "per_purchase"


class GuardrailFinding(Schema):
    category: str
    decision: Literal["block", "flag"]
    reason: str
    source: Literal["rules", "llm"]


class GuardrailResult(Schema):
    """Responsible-use screen of a brief (M1-17). block: nothing is stored or run; flag: allowed, but approval
    needs an explicit human-review acknowledgement."""
    decision: Literal["allow", "flag", "block"]
    findings: list[GuardrailFinding] = []
    requires_human_review: bool = False


class StudyBrief(Schema):
    """Fields the Brief Agent extracts (M1-08). Every field is editable by the user before approval."""
    study_name: str
    business_problem: str
    product_service: str
    category: str = Field(description="Key from GET /api/meta categories")
    current_proposition: Optional[str] = None
    target_market: Optional[str] = None
    target_audience: Optional[str] = None
    geographic_scope: str = Field("egypt", description="Governorate key or 'egypt'")
    primary_decision: str
    alternatives: list[str] = []
    competitors: list[str] = []
    price_range: Optional[PriceRange] = None
    success_metric: Optional[str] = None
    constraints: list[str] = []
    evidence_required: Optional[str] = None
    risk_level: RiskLevel = "medium"
    input_language: InputLanguage = "en"
    missing_information: list[str] = Field([], description="Critical gaps; the run is blocked until they are filled")
    contradictions: list[str] = []
    parsed_by: Literal["llm", "regex", "user"] = "user"
    guardrail: Optional[GuardrailResult] = None


class Hypothesis(Schema):
    text: str
    label: Literal["proposed hypothesis"] = "proposed hypothesis"  # never presented as a fact (7.1)


class CostEstimate(Schema):
    llm_calls: int = Field(ge=0)
    cost_usd: Optional[float] = Field(None, ge=0)
    minutes: Optional[float] = Field(None, ge=0)
    method: str = Field(description="How the estimate was computed, e.g. 'agents x (rounds+1) x scenarios x repeats'")


class StudyDesign(Schema):
    """Output of the Study Designer Agent (M1-09). Nothing runs until approved_at is set."""
    research_questions: list[str]
    hypotheses: list[Hypothesis]
    scenario_ids: list[Id] = []
    proposed_sample_size: int = Field(ge=5)
    sample_size_rationale: str
    rounds: int = Field(3, ge=0, le=5)
    complexity: Literal["low", "medium", "high"] = "medium"
    cost_estimate: Optional[CostEstimate] = None
    approved_by: Optional[Id] = None
    approved_at: Optional[datetime] = None


class Study(Schema):
    id: Id
    organization_id: Optional[Id] = None
    workspace_id: Optional[Id] = None
    created_by: Optional[Id] = None
    title: str
    business_problem: str
    objective: str
    status: StudyStatus = "draft"
    methodology_version: str = "1"
    brief: Optional[StudyBrief] = None
    design: Optional[StudyDesign] = None
    created_at: datetime
    updated_at: datetime


class AudienceFilters(Schema):
    """Only filters the source data supports (M2-05). Unsupported ones are rejected, not approximated."""
    governorate: str = Field("egypt", description="Governorate key or 'egypt' (population-weighted)")
    area: Area = "mix"
    age_min: Optional[int] = Field(None, ge=18)
    age_max: Optional[int] = Field(None, le=100)
    gender: Optional[Literal["female", "male"]] = None
    expenditure_quintiles: list[int] = Field([], description="1 (poorest) to 5; empty = all")
    household_size_min: Optional[int] = Field(None, ge=1)
    household_size_max: Optional[int] = None
    employment: list[str] = []
    education: list[str] = []


class AudienceDefinition(Schema):
    id: Id
    study_id: Id
    name: Optional[str] = None
    filters: AudienceFilters
    source_versions: dict[str, str] = Field({}, description="Dataset name -> version or checksum (data/registry.yaml)")
    weighting_method: str = Field(description="e.g. 'aggregate calibrated selection (fallback)' or 'HIECS survey weights'")
    target_sample_size: int = Field(ge=5)
    coverage_warnings: list[str] = Field([], description="e.g. too few source records for this governorate")
    assumptions: list[ProvenancedValue] = []
