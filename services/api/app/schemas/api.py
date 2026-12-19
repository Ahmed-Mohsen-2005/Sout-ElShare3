"""Request bodies and endpoint-specific responses of /api/v1 (task M1-04). Entities live in the other modules."""
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import Field, model_validator

from .analysis import AnalysisResult, ScenarioResult
from .common import EvidenceStatus, Id, ProvenancedValue, Schema
from .persona import Persona
from .scenario import Offer, ScenarioType
from .simulation import SimulationRun, SocialEdge
from .study import AudienceFilters, StudyBrief, StudyDesign
from .workspace import Organization, Role, User, Workspace


class StudyCreate(Schema):
    workspace_id: Optional[Id] = Field(None, description="Default: the organisation's first workspace")
    title: str
    business_problem: str
    objective: str
    brief: Optional[StudyBrief] = None


class StudyUpdate(Schema):
    """Partial update. Editing an approved study withdraws the approval: the plan must be approved again."""
    title: Optional[str] = None
    business_problem: Optional[str] = None
    objective: Optional[str] = None
    brief: Optional[StudyBrief] = None


class ApproveRequest(Schema):
    approved_by: Optional[Id] = None
    review_acknowledged: bool = Field(False, description="Required when the brief was flagged for human review (M1-17)")


class AudienceCreate(Schema):
    name: Optional[str] = None
    filters: AudienceFilters = AudienceFilters()
    target_sample_size: int = Field(50, ge=5)


class ScenarioCreate(Schema):
    """The first scenario of a study is its baseline; changed_variables of later ones are computed by the server."""
    name: str
    offer: Offer
    scenario_types: list[ScenarioType] = []
    assumptions: list[ProvenancedValue] = []
    hypothetical: bool = False

    @model_validator(mode="after")
    def _discount_needs_list_price(self):
        o = self.offer
        if o.discount_pct and o.list_price is None:
            raise ValueError("give offer.list_price with a discount; the server computes the price after discount")
        return self


class RunCreate(Schema):
    engine: Literal["auto", "llm", "rules"] = "auto"
    rounds: int = Field(3, ge=0, le=5)
    repeats: int = Field(0, ge=0, le=10, description="Repeated runs for stability; 0 = engine default")
    seed: int = 7


class PopulationPreviewRequest(Schema):
    filters: AudienceFilters = AudienceFilters()
    sample_size: int = Field(50, ge=5)
    category: str = "food"
    seed: int = 7


class PopulationPreview(Schema):
    n: int
    weighting_method: str
    composition: dict[str, dict[str, int]] = Field(description="Dimension -> value -> number of personas")
    population_check: list[dict[str, Any]] = Field(description="Sample vs the published targets it was built to match")
    personas: list[Persona] = Field(description="First personas of the sample, with per-fact provenance")
    warnings: list[str] = []
    simulated: Literal[True] = True


class DataSource(Schema):
    file: str
    name: str
    url: Optional[str] = None
    used_for: str
    status: Optional[EvidenceStatus] = Field(None, description="null when the file mixes published values and assumptions")


class DataCoverage(Schema):
    dataset_version: str = Field(description="Checksum of every engine input file")
    datasets: list[DataSource]
    supported_filters: list[str]
    note: str


class RunSummary(Schema):
    run: SimulationRun
    scenario_results: list[ScenarioResult]
    recommendations: list[str]
    data_provenance: list[dict[str, Any]]


class ObjectionCount(Schema):
    scenario_id: Id
    key: str
    label_ar: Optional[str] = None
    count: int
    pct: float = Field(description="Share of all agents in the scenario, final round")


class RoundStat(Schema):
    """Interest and stated intent are different measures (blueprint 2.3 principle 3); both are reported per round."""
    scenario_id: Id
    round_number: int
    mean_intent: float
    intent_sd: float
    stated_intent_pct: float = Field(description="Share of agents with stated intent >= 4 of 5 (would buy)")
    interest_pct: Optional[float] = Field(None, description="Share of agents interested: interest score >= 0.5; "
                                                            "intent >= 3 when the engine stored no interest score")
    interest_method: Optional[Literal["interest_score>=0.5", "intent>=3"]] = Field(
        None, description="How interest_pct was measured; the API always sets it. null only on engine rows that "
                          "carry no interest measure yet (never filled in from stated intent)")
    interested_pct: float = Field(description="@deprecated Alias of stated_intent_pct, kept for one release; "
                                              "use stated_intent_pct", json_schema_extra={"deprecated": True})
    changed: int = Field(description="Agents whose stated intent changed in this round")

    @model_validator(mode="before")
    @classmethod
    def _alias(cls, data):
        """Rows from producers that only know the old name (the engine's round_stats until #97) still validate."""
        if isinstance(data, dict):
            if "stated_intent_pct" not in data and "interested_pct" in data:
                data = {**data, "stated_intent_pct": data["interested_pct"]}
            if "interested_pct" not in data and "stated_intent_pct" in data:
                data = {**data, "interested_pct": data["stated_intent_pct"]}
        return data


class Influencer(Schema):
    persona_id: Id
    mentions: int = Field(description="Times other agents named this persona as having changed their mind")


class SocialSummary(Schema):
    edges: list[SocialEdge]
    rounds: list[RoundStat]
    top_influencers: list[Influencer]
    diversity_drop_pct: dict[str, float] = Field(description="Scenario -> fall in intent spread from round 0 to the last round")
    herding_flag: dict[str, bool] = Field(description="Scenario -> spread fell by more than 35%")
    graph_status: Literal["assumption"] = "assumption"  # a modelled network, not a measured one


class PricingResponse(Schema):
    acceptance_curve: list[AnalysisResult]
    willingness_to_pay: list[AnalysisResult]


class TrustOverview(Schema):
    data: DataCoverage
    benchmarks: int
    evaluations: int
    benchmark_status: str
    confidence_rubric: str
    known_limitations: list[str]


class BriefRequest(Schema):
    text: str = Field(min_length=3, description="The idea in Egyptian Arabic, English or Franco-Arabic")


class BriefResult(Schema):
    brief: StudyBrief = Field(description="Every field is editable; missing_information blocks approval")
    llm_usage: Optional[dict[str, Any]] = Field(None, description="Tokens, cost and prompt version when an LLM was used")


class DesignProposal(Schema):
    """Study Designer output (M1-09). Not saved: edit, then POST /studies/{id}/design and /scenarios, then approve."""
    design: StudyDesign
    proposed_scenarios: list[ScenarioCreate]
    plan_preview: list[str]
    warnings: list[str] = []
    llm_usage: Optional[dict[str, Any]] = None


PIPELINE_NODES = ["brief", "study_design", "user_approval", "population_sampling", "persona_construction",
                  "individual_simulation", "social_rounds", "scenario_comparison", "statistical_analysis",
                  "trust_checks", "decision_report"]  # blueprint 9.2


class NodeRecord(Schema):
    node: str
    status: Literal["pending", "running", "done", "waiting", "failed"] = "pending"
    detail: str = ""
    finished_at: Optional[datetime] = None


class TrustCheck(Schema):
    check: str
    passed: bool
    detail: str


class PipelineState(Schema):
    """Explicit state passed between orchestrator nodes (M1-07); saved after every node."""
    study_id: Id
    status: Literal["running", "awaiting_approval", "completed", "failed"]
    nodes: list[NodeRecord]
    run_id: Optional[Id] = None
    report_id: Optional[Id] = None
    trust_checks: list[TrustCheck] = []
    warnings: list[str] = []
    llm_usage: list[dict[str, Any]] = []


class PipelineStart(Schema):
    text: str = Field(min_length=3, description="The business idea in Egyptian Arabic, English or Franco-Arabic")
    title: Optional[str] = None


class PipelineResume(Schema):
    engine: Literal["auto", "llm", "rules"] = "auto"
    seed: int = 7


class PlaybackCreate(Schema):
    speed: float = Field(20, gt=0, le=10000, description="Events per second while playing")
    paused: bool = False
    start_after: int = Field(-1, ge=-1, description="Start after this event seq (-1 = from the beginning)")


class PlaybackControl(Schema):
    action: Literal["pause", "resume", "step", "replay", "seek", "speed"]
    steps: int = Field(1, ge=1, le=10000, description="For step: how many events, or rounds with unit=round")
    unit: Literal["event", "round"] = "event"
    seq: Optional[int] = Field(None, ge=-1, description="For seek: continue after this event seq")
    speed: Optional[float] = Field(None, gt=0, le=10000)


class PlaybackState(Schema):
    """Control-room playback over a run's stored events (live or finished run). Playback never passes the
    latest event the engine has produced."""
    session_id: Id
    run_id: Id
    state: Literal["playing", "paused"]
    cursor: int = Field(description="Seq of the last event delivered")
    speed: float
    pending_steps: int
    step_unit: Literal["event", "round"]
    latest_seq: int
    run_status: str


class AgentSnapshot(Schema):
    persona_id: Id
    decision: str
    intent: int
    objections: list[str]
    reason: str
    influenced_by: list[Id]


class RoundSnapshot(Schema):
    """State of one scenario at one round, from stored reactions (replay jump)."""
    run_id: Id
    scenario_id: Id
    round_number: int
    stats: RoundStat
    agents: list[AgentSnapshot]


class CouncilEvidence(Schema):
    fact: str
    value: Any
    ref: Optional[Id] = Field(None, description="Scenario the fact was read from")


class CouncilLens(Schema):
    """One analytical lens of the Adversarial Consumer Council (M1-14). A way of reading the evidence, not a
    measured population segment."""
    lens: str
    label: str
    is_population_segment: Literal[False] = False
    argument: str
    evidence: list[CouncilEvidence]
    severity: Literal["low", "medium", "high"] = Field(description="Rule: >= 30 high, >= 15 medium, on the share of agents "
                                                                    "affected (%); household budget lens: the larger of that and "
                                                                    "the poorest-richest quintile gap in stated intent (points)")
    worded_by: Literal["rules", "llm"] = "rules"


class CouncilObjection(Schema):
    objection: str
    scenario: str
    pct: float = Field(description="Share of agents in that scenario, final round")


class CouncilReport(Schema):
    run_id: Id
    scenario_reviewed: Id = Field(description="The scenario with the highest stated intent")
    lenses: list[CouncilLens]
    strongest_objections: list[CouncilObjection]
    failure_conditions: list[str]
    contradictory_evidence: list[str]
    unanswered_questions: list[str]
    disproving_experiments: list[str]
    note: str = "Analytical lenses applied to simulated results, not measured segments or real consumers."
    llm_usage: Optional[dict[str, Any]] = None


class NextTestCandidate(Schema):
    """One candidate experiment (M1-15). Score = heuristic expected reduction of decision uncertainty; see score_method."""
    id: str = Field(description="Stable id: kind plus parameter")
    kind: Literal["larger_sample", "more_repeats", "price_point", "channel", "real_world_pilot", "missing_information"]
    title: str
    reasoning: str
    expected_effect: str
    score: float
    score_method: str
    runnable: bool = Field(description="False: needs real-world data or information, not a simulation")
    scenario: Optional[ScenarioCreate] = None
    sample_size: Optional[int] = None
    repeats: Optional[int] = None


class NextTestProposal(Schema):
    run_id: Id
    candidates: list[NextTestCandidate]
    recommended: Optional[str] = None
    note: str = "Nothing runs until you approve a candidate. Scores are heuristics, not probabilities."


class NextTestApprove(Schema):
    candidate_id: str
    approved_by: Optional[Id] = None
    engine: Literal["auto", "llm", "rules"] = "auto"

class Upload(Schema):
    id: Id
    media_type: Literal["image/png", "image/jpeg", "image/webp"]
    bytes: int
    sha256: str


# ------------------------------------------------------------------ accounts and workspaces (M1-20)
class Signup(Schema):
    organization_name: str = Field(min_length=2)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8)
    display_name: str


class LoginRequest(Schema):
    email: str
    password: str


class Me(Schema):
    user: User
    organization: Organization
    role: Role
    workspaces: list[Workspace]
    auth: Literal["on", "off"]


class LoginResult(Schema):
    token: str = Field(description="Send as 'Authorization: Bearer <token>'; also set as the ses_session cookie")
    expires_at: datetime
    me: Me


class UserCreate(Schema):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    display_name: str
    role: Role = "analyst"
    password: str = Field(min_length=8)


class WorkspaceCreate(Schema):
    name: str = Field(min_length=1)


class SavedAudienceCreate(Schema):
    name: str
    filters: AudienceFilters = AudienceFilters()
    target_sample_size: int = Field(50, ge=5)


class SavedAudience(SavedAudienceCreate):
    id: Id
    organization_id: Id
    created_by: Optional[Id] = None
    created_at: datetime


# ------------------------------------------------------------------ privacy (M1-23)
class OrgSettings(Schema):
    retention_days: Optional[int] = Field(None, ge=1, description="Runs older than this are purged; null keeps them")
    allow_llm_agents: bool = Field(True, description="False: runs, briefs, design and council use rules only, so no "
                                                     "study text is sent to an LLM provider")
    allow_uploads: bool = True


class OrgSettingsUpdate(Schema):
    retention_days: Optional[int] = Field(None, ge=1)
    allow_llm_agents: Optional[bool] = None
    allow_uploads: Optional[bool] = None
    clear_retention: bool = Field(False, description="True: keep runs forever (retention_days = null)")


class PurgeResult(Schema):
    retention_days: Optional[int]
    cutoff: Optional[datetime]
    runs_deleted: int


class DeleteOrgData(Schema):
    confirm: str = Field(description="Type the organisation's name exactly")


class DeletionResult(Schema):
    studies_deleted: int
    runs_deleted: int
    saved_audiences_deleted: int
    kept: list[str]


class AbuseReportCreate(Schema):
    resource_type: Literal["study", "run", "report", "other"]
    resource_id: Optional[Id] = None
    reason: Literal["political_manipulation", "discrimination", "impersonation", "harmful_content",
                    "privacy", "other"]
    details: str = Field(min_length=5, max_length=4000)


class AbuseReport(AbuseReportCreate):
    id: Id
    organization_id: Id
    reporter_id: Id
    status: Literal["open", "reviewed", "closed"] = "open"
    created_at: datetime


# ------------------------------------------------------------------ collaboration, API access, usage (M1-21)
CommentTarget = Literal["study", "run", "report"]


class CommentCreate(Schema):
    resource_type: CommentTarget
    resource_id: Id
    body: str = Field(min_length=1, max_length=5000)
    parent_id: Optional[Id] = None


class Comment(CommentCreate):
    id: Id
    organization_id: Id
    user_id: Id
    resolved: bool = False
    created_at: datetime


class ShareCreate(Schema):
    expires_in_days: int = Field(7, ge=1, le=90)


class ShareLinkInfo(Schema):
    id: Id
    report_id: Id
    url: str = Field(description="Shown once; anyone with it can read this report until it expires or is revoked")
    expires_at: datetime


class ApiKeyCreate(Schema):
    name: str = Field(min_length=1, max_length=200)
    role: Literal["viewer", "analyst"] = "analyst"


class ApiKeyInfo(Schema):
    id: Id
    name: str
    prefix: str
    role: str
    created_at: datetime
    last_used_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None


class ApiKeyCreated(ApiKeyInfo):
    key: str = Field(description="Shown once. Send as 'Authorization: Bearer <key>' or 'X-API-Key: <key>'")


class PlanLimits(Schema):
    runs_per_month: Optional[int] = Field(None, description="null = no limit")
    max_agents: Optional[int] = None


class Plan(Schema):
    name: str
    limits: PlanLimits
    price: Optional[str] = Field(None, description="Not set: prices are validated in pilots first (blueprint 18.2)")


class PlanChange(Schema):
    plan: str


class Usage(Schema):
    organization_id: Id
    plan: str
    period: str = Field(description="YYYY-MM (UTC)")
    runs: int
    agents_simulated: int
    llm_calls: int
    input_tokens: int
    output_tokens: int
    llm_cost_usd: Optional[float] = Field(None, description="null when a run's cost is unknown")
    reports: int
    limits: PlanLimits
    runs_remaining: Optional[int] = None


class FuturesRequest(Schema):
    """Parallel Egypt request (M3-12). Futures: higher_price_pressure, lower_purchasing_power, competitor_promotion,
    better_delivery, positioning; default all. Magnitudes override the defaults (e.g. {"higher_price_pressure": 40})."""
    futures: Optional[list[str]] = None
    magnitudes: Optional[dict[str, Any]] = None
    repeats: int = Field(2, ge=1, le=5)
    sensitivity: bool = True
