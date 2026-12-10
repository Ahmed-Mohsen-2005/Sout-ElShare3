"""Synthetic personas: profile, per-fact provenance and behavioural state (blueprint 7.2, 7.3; tasks M2-06, M2-07).

A persona is a simulated household member built from published aggregates or survey microdata.
It is never a real, interviewed Egyptian: synthetic name and ID only.
"""
from typing import Literal, Optional

from pydantic import Field

from .common import EvidenceStatus, Id, Scalar, Schema


class PersonaFact(Schema):
    """One attribute and its origin. Matches the `facts` items in the legacy run payload."""
    key: str
    label: str = Field(description="Display label (Egyptian Arabic in the current engine)")
    value: Scalar
    status: EvidenceStatus
    source: str
    url: Optional[str] = None
    # Added while merging M2-06: the persona engine now carries the full provenance model of
    # blueprint 2.3 on every fact, and this model forbids extra keys, so no run could be stored
    # without them. Additive and optional - payloads without them validate unchanged.
    # Flagged for M1's review; M2 does not own services/api/app/schemas/ (CLAUDE.md).
    layer: Optional[Literal["observed", "derived", "modelled", "generated"]] = Field(
        None, description="How the value came to exist, from source data to generator")
    confidence: Optional[Literal["high", "medium", "low"]] = Field(
        None, description="How much weight this fact carries")
    missing: Optional[bool] = Field(
        None, description="True when no source gives this fact; shown as missing, never filled in")


class PersonaProfile(Schema):
    """Stable facts. Never changed by the simulation (7.3)."""
    gender: Literal["female", "male"]
    age: int = Field(ge=18, le=100)
    governorate: str = Field(description="Governorate key")
    governorate_name: str
    stratum: str = Field(description="HIECS stratum, e.g. 'lower_rural'")
    urban: bool
    place: str
    household_size: int = Field(ge=1)
    children: int = Field(ge=0)
    expenditure_quintile: int = Field(ge=1, le=5)
    per_capita_exp_2122: float = Field(ge=0, description="EGP per month at 2021/22 prices (HIECS vintage)")
    household_exp_now: float = Field(ge=0, description="EGP per month, CPI-adjusted to today")
    category_budget_now: float = Field(ge=0, description="EGP per month for the study's category")
    food_share: float = Field(ge=0, le=1)
    food_insecure: bool
    internet: bool
    online_daily: bool
    news_source: str
    occupation: str
    employed: bool


class StateVariable(Schema):
    """A modelled behavioural variable: not a fact about a real person, so it carries its estimation method."""
    value: Optional[float] = None
    method: str
    status: EvidenceStatus = "assumption"


class MemoryEntry(Schema):
    round_number: int = Field(ge=0)
    scenario_id: Optional[Id] = None
    event: str = Field(description="What happened in the simulation, e.g. 'heard A-012 say the fee is too high'")
    changed: list[str] = Field([], description="State variables this event changed")


class PersonaState(Schema):
    """Behavioural state (M2-07). Every change is recorded in memory with its reason; replayable from the initial state."""
    category_familiarity: Optional[StateVariable] = None
    brand_familiarity: Optional[StateVariable] = None
    price_sensitivity: Optional[StateVariable] = None
    trust_propensity: Optional[StateVariable] = None
    convenience_preference: Optional[StateVariable] = None
    quality_value_priority: Optional[StateVariable] = None
    awareness: Optional[StateVariable] = None
    sentiment: Optional[StateVariable] = None
    interest: Optional[StateVariable] = None
    purchase_intent: Optional[StateVariable] = None
    objections: list[str] = []
    exposure_history: list[str] = []
    social_links: list[Id] = Field([], description="Persona ids this persona is connected to")
    memory: list[MemoryEntry] = []


class Persona(Schema):
    id: Id = Field(description="Synthetic id, e.g. 'A-001'. Never a source respondent id")
    study_id: Optional[Id] = None
    synthetic_name: str
    is_synthetic: Literal[True] = True
    profile: PersonaProfile
    facts: list[PersonaFact]
    confidence_flags: list[str] = []
    missing_data: list[str] = Field([], description="Fields with no source data (shown in the UI, not hidden)")
    initial_state: Optional[PersonaState] = None
