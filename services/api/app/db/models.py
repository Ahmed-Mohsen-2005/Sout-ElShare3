"""SQLAlchemy tables for the v1 schemas (task M1-03, blueprint 14.1, 14.2).

Column names equal the schema field names, so rows convert to and from the Pydantic models without
mapping tables (see repository.py). Nested objects are JSON columns; anything queried or joined on is a
real column. Every run keeps its full version set (14.2) and its original request, so it can be replayed.
"""
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Json = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: Json, list[Any]: Json}


def fk(target, nullable=False, **kw):
    return mapped_column(String(255), ForeignKey(target, ondelete="CASCADE"), nullable=nullable, index=True, **kw)


# --------------------------------------------------------------------------- workspace
class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    plan: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    organization_id: Mapped[str] = fk("organizations.id")
    email: Mapped[str] = mapped_column(String(320), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    password_hash: Mapped[Optional[str]] = mapped_column(String(255))  # scrypt; never returned by the API


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    organization_id: Mapped[str] = fk("organizations.id")
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SessionRow(Base):
    """Login sessions (M1-20). Only the SHA-256 of the token is stored."""
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = fk("users.id")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SavedAudience(Base):
    __tablename__ = "saved_audiences"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    organization_id: Mapped[str] = fk("organizations.id")
    name: Mapped[str] = mapped_column(String(200))
    filters: Mapped[dict[str, Any]] = mapped_column(Json)
    target_sample_size: Mapped[int] = mapped_column(Integer)
    created_by: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    organization_id: Mapped[str] = mapped_column(String(255), index=True)
    user_id: Mapped[str] = mapped_column(String(255), index=True)
    action: Mapped[str] = mapped_column(String(80))
    resource_type: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[str] = mapped_column(String(255))
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", Json)


# --------------------------------------------------------------------------- study and audience
class Study(Base):
    __tablename__ = "studies"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    organization_id: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    workspace_id: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(300))
    business_problem: Mapped[str] = mapped_column(Text)
    objective: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), index=True)
    methodology_version: Mapped[str] = mapped_column(String(20))
    brief: Mapped[Optional[dict[str, Any]]] = mapped_column(Json)
    design: Mapped[Optional[dict[str, Any]]] = mapped_column(Json)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AudienceDefinition(Base):
    __tablename__ = "audience_definitions"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    study_id: Mapped[str] = fk("studies.id")
    name: Mapped[Optional[str]] = mapped_column(String(200))
    filters: Mapped[dict[str, Any]] = mapped_column(Json)
    source_versions: Mapped[dict[str, Any]] = mapped_column(Json)
    weighting_method: Mapped[str] = mapped_column(String(200))
    target_sample_size: Mapped[int] = mapped_column(Integer)
    coverage_warnings: Mapped[list[Any]] = mapped_column(Json)
    assumptions: Mapped[list[Any]] = mapped_column(Json)


class Scenario(Base):
    __tablename__ = "scenarios"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    study_id: Mapped[Optional[str]] = fk("studies.id", nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    is_baseline: Mapped[bool] = mapped_column(Boolean)
    baseline_id: Mapped[Optional[str]] = mapped_column(String(255))
    scenario_types: Mapped[list[Any]] = mapped_column(Json)
    offer: Mapped[dict[str, Any]] = mapped_column(Json)
    changed_variables: Mapped[dict[str, Any]] = mapped_column(Json)
    assumptions: Mapped[list[Any]] = mapped_column(Json)
    hypothetical: Mapped[bool] = mapped_column(Boolean)
    version: Mapped[int] = mapped_column(Integer)


# --------------------------------------------------------------------------- runs
class SimulationRun(Base):
    __tablename__ = "simulation_runs"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    study_id: Mapped[Optional[str]] = fk("studies.id", nullable=True)
    audience_id: Mapped[Optional[str]] = mapped_column(String(255))
    scenario_ids: Mapped[list[Any]] = mapped_column(Json)
    status: Mapped[str] = mapped_column(String(20), index=True)
    engine: Mapped[str] = mapped_column(String(10))
    sample_size: Mapped[int] = mapped_column(Integer)
    rounds: Mapped[int] = mapped_column(Integer)
    seed: Mapped[int] = mapped_column(Integer)
    repeats: Mapped[int] = mapped_column(Integer)
    # blueprint 14.2: every version needed to replay the run, as queryable columns
    v_app: Mapped[str] = mapped_column(String(40))
    v_dataset: Mapped[Optional[str]] = mapped_column(String(80))
    v_sampling_method: Mapped[Optional[str]] = mapped_column(String(120))
    v_persona_schema: Mapped[str] = mapped_column(String(40))
    v_behavioral_model: Mapped[str] = mapped_column(String(80))
    v_social_model: Mapped[str] = mapped_column(String(80))
    v_llm_provider: Mapped[Optional[str]] = mapped_column(String(40))
    v_llm_model: Mapped[Optional[str]] = mapped_column(String(80))
    v_prompt_template: Mapped[Optional[str]] = mapped_column(String(200))
    v_scenario: Mapped[Optional[str]] = mapped_column(String(40))
    v_analysis_code: Mapped[Optional[str]] = mapped_column(String(80))
    v_confidence_rubric: Mapped[Optional[str]] = mapped_column(String(40))
    cost: Mapped[dict[str, Any]] = mapped_column(Json)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    error: Mapped[Optional[dict[str, Any]]] = mapped_column(Json)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    # not in the API schema: what is needed to replay and to explain the run
    request: Mapped[dict[str, Any]] = mapped_column(Json)              # the exact study request, seed included
    data_provenance: Mapped[list[Any]] = mapped_column(Json)           # every data value used, with status and source
    population_check: Mapped[list[Any]] = mapped_column(Json)
    recommendations: Mapped[list[Any]] = mapped_column(Json)
    legacy_run_id: Mapped[Optional[int]] = mapped_column(Integer)      # row in the legacy /api/runs store
    payload: Mapped[Optional[dict[str, Any]]] = mapped_column(Json)    # full engine result: the report source (hosted)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Persona(Base):
    __tablename__ = "personas"
    run_id: Mapped[str] = mapped_column(String(255), ForeignKey("simulation_runs.id", ondelete="CASCADE"), primary_key=True)
    id: Mapped[str] = mapped_column(String(255), primary_key=True)   # synthetic id, unique within a run
    study_id: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    synthetic_name: Mapped[str] = mapped_column(String(200))
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    profile: Mapped[dict[str, Any]] = mapped_column(Json)
    facts: Mapped[list[Any]] = mapped_column(Json)
    confidence_flags: Mapped[list[Any]] = mapped_column(Json)
    missing_data: Mapped[list[Any]] = mapped_column(Json)
    initial_state: Mapped[Optional[dict[str, Any]]] = mapped_column(Json)


class AgentReaction(Base):
    __tablename__ = "agent_reactions"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    run_id: Mapped[str] = fk("simulation_runs.id")
    scenario_id: Mapped[str] = mapped_column(String(255))
    persona_id: Mapped[str] = mapped_column(String(255))
    round_number: Mapped[int] = mapped_column(Integer)
    repeat: Mapped[int] = mapped_column(Integer, default=0)
    structured_response: Mapped[dict[str, Any]] = mapped_column(Json)
    generated_explanation: Mapped[str] = mapped_column(Text)
    explanation_engine: Mapped[str] = mapped_column(String(10))
    evidence_flags: Mapped[list[Any]] = mapped_column(Json)
    __table_args__ = (Index("ix_reactions_run_scenario_round", "run_id", "scenario_id", "round_number"),)


class OpinionState(Base):
    __tablename__ = "opinion_states"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    run_id: Mapped[str] = fk("simulation_runs.id")
    scenario_id: Mapped[str] = mapped_column(String(255))
    persona_id: Mapped[str] = mapped_column(String(255))
    round_number: Mapped[int] = mapped_column(Integer)
    awareness: Mapped[Optional[float]] = mapped_column(Float)
    sentiment: Mapped[Optional[float]] = mapped_column(Float)
    interest: Mapped[Optional[float]] = mapped_column(Float)
    stated_intent: Mapped[int] = mapped_column(Integer)
    raw_intent: Mapped[Optional[float]] = mapped_column(Float)
    changed: Mapped[bool] = mapped_column(Boolean)
    change_reason: Mapped[Optional[str]] = mapped_column(Text)
    influenced_by: Mapped[list[Any]] = mapped_column(Json)
    __table_args__ = (Index("ix_opinions_run_scenario_round", "run_id", "scenario_id", "round_number"),)


class SocialEdge(Base):
    __tablename__ = "social_edges"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    run_id: Mapped[str] = fk("simulation_runs.id")
    source_persona_id: Mapped[str] = mapped_column(String(255))
    target_persona_id: Mapped[str] = mapped_column(String(255))
    relationship_type: Mapped[str] = mapped_column(String(20))
    influence_weight: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20))


class RunEvent(Base):
    """Progress events, stored so an SSE client can resume from `seq` (M1-05)."""
    __tablename__ = "run_events"
    run_id: Mapped[str] = mapped_column(String(255), ForeignKey("simulation_runs.id", ondelete="CASCADE"), primary_key=True)
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    type: Mapped[str] = mapped_column(String(30))
    scenario_id: Mapped[Optional[str]] = mapped_column(String(255))
    round_number: Mapped[Optional[int]] = mapped_column(Integer)
    persona_id: Mapped[Optional[str]] = mapped_column(String(255))
    payload: Mapped[dict[str, Any]] = mapped_column(Json)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# --------------------------------------------------------------------------- results
class AnalysisResult(Base):
    __tablename__ = "analysis_results"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    run_id: Mapped[str] = fk("simulation_runs.id")
    scenario_id: Mapped[Optional[str]] = mapped_column(String(255))
    metric_name: Mapped[str] = mapped_column(String(80))
    segment_key: Mapped[str] = mapped_column(String(120))
    metric_value: Mapped[Optional[float]] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(10))
    n: Mapped[int] = mapped_column(Integer)
    uncertainty: Mapped[Optional[dict[str, Any]]] = mapped_column(Json)
    method: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    __table_args__ = (Index("ix_results_run_metric", "run_id", "scenario_id", "metric_name"),)


class ScenarioResult(Base):
    __tablename__ = "scenario_results"
    run_id: Mapped[str] = mapped_column(String(255), ForeignKey("simulation_runs.id", ondelete="CASCADE"), primary_key=True)
    scenario_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    n: Mapped[int] = mapped_column(Integer)
    measures: Mapped[dict[str, Any]] = mapped_column(Json)
    stated_intent_interval: Mapped[Optional[dict[str, Any]]] = mapped_column(Json)
    stability: Mapped[Optional[dict[str, Any]]] = mapped_column(Json)
    confidence: Mapped[dict[str, Any]] = mapped_column(Json)


class Benchmark(Base):
    __tablename__ = "benchmarks"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    dataset_version: Mapped[str] = mapped_column(String(120))
    question_id: Mapped[str] = mapped_column(String(80), index=True)
    question_text: Mapped[str] = mapped_column(Text)
    question_type: Mapped[str] = mapped_column(String(20))
    answer_options: Mapped[list[Any]] = mapped_column(Json)
    benchmark_split: Mapped[str] = mapped_column(String(20))
    used_in_persona_construction: Mapped[bool] = mapped_column(Boolean, default=False)
    observed_distribution: Mapped[dict[str, Any]] = mapped_column(Json)
    subgroup_distributions: Mapped[dict[str, Any]] = mapped_column(Json)
    weighted: Mapped[bool] = mapped_column(Boolean)
    evaluation_method: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    url: Mapped[Optional[str]] = mapped_column(Text)


class ValidationResult(Base):
    __tablename__ = "validation_results"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    benchmark_id: Mapped[str] = fk("benchmarks.id")
    run_id: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    model_version: Mapped[str] = mapped_column(String(80))
    dataset_version: Mapped[str] = mapped_column(String(120))
    simulated_distribution: Mapped[dict[str, Any]] = mapped_column(Json)
    metrics: Mapped[dict[str, Any]] = mapped_column(Json)
    subgroup_metrics: Mapped[dict[str, Any]] = mapped_column(Json)
    n_agents: Mapped[int] = mapped_column(Integer)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    study_id: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    run_id: Mapped[str] = fk("simulation_runs.id")
    report_type: Mapped[str] = mapped_column(String(20))
    format: Mapped[str] = mapped_column(String(10))
    storage_location: Mapped[Optional[str]] = mapped_column(Text)
    sections: Mapped[list[Any]] = mapped_column(Json)
    simulated_notice: Mapped[str] = mapped_column(Text)
    trust_review: Mapped[Optional[dict[str, Any]]] = mapped_column(Json)  # Trust Agent review (issue #77)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PipelineStateRow(Base):
    """Orchestrator state per study (M1-07)."""
    __tablename__ = "pipeline_states"
    study_id: Mapped[str] = mapped_column(String(255), ForeignKey("studies.id", ondelete="CASCADE"), primary_key=True)
    state: Mapped[dict[str, Any]] = mapped_column(Json)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OrganizationSettings(Base):
    """Organisation-level privacy controls (M1-23)."""
    __tablename__ = "organization_settings"
    organization_id: Mapped[str] = mapped_column(String(255), ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True)
    retention_days: Mapped[Optional[int]] = mapped_column(Integer)
    allow_llm_agents: Mapped[bool] = mapped_column(Boolean, default=True)
    allow_uploads: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AbuseReport(Base):
    __tablename__ = "abuse_reports"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    organization_id: Mapped[str] = mapped_column(String(255), index=True)
    reporter_id: Mapped[str] = mapped_column(String(255))
    resource_type: Mapped[str] = mapped_column(String(20))
    resource_id: Mapped[Optional[str]] = mapped_column(String(255))
    reason: Mapped[str] = mapped_column(String(40))
    details: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Comment(Base):
    """Discussion on a study, run or report (M1-21)."""
    __tablename__ = "comments"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    organization_id: Mapped[str] = mapped_column(String(255), index=True)
    resource_type: Mapped[str] = mapped_column(String(20))
    resource_id: Mapped[str] = mapped_column(String(255), index=True)
    parent_id: Mapped[Optional[str]] = mapped_column(String(255))
    user_id: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ShareLink(Base):
    """Read-only link to a report for people without an account. Only the SHA-256 of the token is stored."""
    __tablename__ = "share_links"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    report_id: Mapped[str] = fk("reports.id")
    organization_id: Mapped[str] = mapped_column(String(255), index=True)
    created_by: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class ApiKey(Base):
    """Organisation API key for programmatic access (agencies). Only the SHA-256 of the key is stored."""
    __tablename__ = "api_keys"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    organization_id: Mapped[str] = fk("organizations.id")
    name: Mapped[str] = mapped_column(String(200))
    prefix: Mapped[str] = mapped_column(String(20))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    role: Mapped[str] = mapped_column(String(20))
    created_by: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class CreativeJob(Base):
    """One creative comparison (issue #79): request, guardrail result and the engine result, by organisation."""
    __tablename__ = "creative_jobs"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    organization_id: Mapped[str] = mapped_column(String(255), index=True)
    study_id: Mapped[Optional[str]] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20), index=True)
    engine_used: Mapped[Optional[str]] = mapped_column(String(10))
    request: Mapped[dict[str, Any]] = mapped_column(Json)
    guardrail: Mapped[dict[str, Any]] = mapped_column(Json)
    result: Mapped[Optional[dict[str, Any]]] = mapped_column(Json)
    error: Mapped[Optional[dict[str, Any]]] = mapped_column(Json)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
