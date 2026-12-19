"""Shared v1 contracts (task M1-02). Every service and the web app code against these.

Changing a schema: open a PR that tags all four members (CLAUDE.md), then regenerate the OpenAPI file and
TypeScript types with `python -m services.api.app.schemas.export`; a test fails if they are out of date.
"""
from .api import (FuturesRequest, ApiKeyCreate, ApiKeyCreated, ApiKeyInfo, Comment, CommentCreate, CommentTarget, Plan, PlanChange, PlanLimits, ShareCreate, ShareLinkInfo, Usage, AbuseReport, AbuseReportCreate, DeleteOrgData, DeletionResult, OrgSettings, OrgSettingsUpdate, PurgeResult, LoginRequest, LoginResult, Me, SavedAudience, SavedAudienceCreate, Signup, UserCreate, WorkspaceCreate, Upload, NextTestApprove, NextTestCandidate, NextTestProposal, CouncilEvidence, CouncilLens, CouncilObjection, CouncilReport, AgentSnapshot, PlaybackControl, PlaybackCreate, PlaybackState, RoundSnapshot, PIPELINE_NODES, NodeRecord, PipelineResume, PipelineStart, PipelineState, TrustCheck,
                  ApproveRequest, AudienceCreate, BriefRequest, BriefResult, DesignProposal, DataCoverage, DataSource, Influencer, ObjectionCount,
                  PopulationPreview, PopulationPreviewRequest, PricingResponse, RoundStat, RunCreate, RunSummary,
                  ScenarioCreate, SocialSummary, StudyCreate, StudyUpdate, TrustOverview)
from .analysis import (AnalysisResult, EvidenceEdge, EvidenceGraph, EvidenceNode, Measures, Recommendation,
                       ScenarioResult)
from .common import (SCHEMA_VERSION, ConfidenceAssessment, CostMetadata, Interval, Provenance, ProvenancedValue,
                     RunVersions, Stability)
from .persona import MemoryEntry, Persona, PersonaFact, PersonaProfile, PersonaState, StateVariable
from .report import REPORT_SECTIONS, SIMULATED_NOTICE, Report, ReportClaim, ReportSection, TrustReview
from .scenario import Offer, Scenario
from .simulation import (AgentReaction, OpinionState, RunError, RunEvent, SimulationRun, SocialEdge,
                         StructuredResponse, WillingnessToPay)
from .study import (GuardrailFinding, GuardrailResult, AudienceDefinition, AudienceFilters, CostEstimate, Hypothesis, PriceRange, Study, StudyBrief,
                    StudyDesign)
from .trust import Benchmark, ValidationResult
from .workspace import AuditEvent, Organization, User, Workspace

# Top-level entities (blueprint 14.1) plus the composite responses the API returns.
ALL_MODELS = [
    Organization, User, Workspace, Study, StudyBrief, StudyDesign, AudienceDefinition, Persona, Scenario, SimulationRun,
    AgentReaction, OpinionState, SocialEdge, RunEvent, AnalysisResult, Measures, ScenarioResult, EvidenceGraph,
    Benchmark, ValidationResult, Report, AuditEvent, Provenance,
]

API_MODELS = [FuturesRequest, CommentCreate, Comment, ShareCreate, ShareLinkInfo, ApiKeyCreate, ApiKeyInfo, ApiKeyCreated, PlanLimits, Plan, PlanChange, Usage, OrgSettings, OrgSettingsUpdate, PurgeResult, DeleteOrgData, DeletionResult, AbuseReportCreate, AbuseReport, Signup, LoginRequest, LoginResult, Me, UserCreate, WorkspaceCreate, SavedAudienceCreate, SavedAudience, Upload, NextTestCandidate, NextTestProposal, NextTestApprove, CouncilEvidence, CouncilLens, CouncilObjection, CouncilReport, PlaybackCreate, PlaybackControl, PlaybackState, AgentSnapshot, RoundSnapshot, NodeRecord, TrustCheck, PipelineState, PipelineStart, PipelineResume, BriefRequest, BriefResult, DesignProposal, StudyCreate, StudyUpdate, ApproveRequest, AudienceCreate, ScenarioCreate, RunCreate, PopulationPreviewRequest,
              PopulationPreview, DataSource, DataCoverage, RunSummary, ObjectionCount, RoundStat, Influencer,
              SocialSummary, PricingResponse, TrustOverview]

__all__ = [m.__name__ for m in ALL_MODELS + API_MODELS] + ["API_MODELS",
    "SCHEMA_VERSION", "ALL_MODELS", "REPORT_SECTIONS", "SIMULATED_NOTICE", "AudienceFilters", "GuardrailFinding", "GuardrailResult", "ConfidenceAssessment",
    "CostEstimate", "CostMetadata", "EvidenceEdge", "EvidenceNode", "Hypothesis", "Interval", "MemoryEntry", "Offer",
    "PersonaFact", "PersonaProfile", "PersonaState", "PriceRange", "ProvenancedValue", "Recommendation",
    "ReportClaim", "ReportSection", "RunError", "RunVersions", "Stability", "StateVariable", "StructuredResponse",
    "WillingnessToPay",
]

# Creative comparison API (issue #79)
from .creative import (CreativeCompareRequest, CreativeComparison, CreativeDimensions, CreativeInput,  # noqa: E402
                       CreativeJob, CreativeRow, CreativeSegmentRow, CreativeVsBaseline)
API_MODELS += [CreativeInput, CreativeCompareRequest, CreativeDimensions, CreativeSegmentRow, CreativeVsBaseline,
               CreativeRow, CreativeComparison, CreativeJob]
API_MODELS += [TrustReview]  # report Trust Agent review (issue #77)
