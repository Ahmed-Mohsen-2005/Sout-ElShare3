"""Decision report (blueprint 7.7, 8.12, 14.1; tasks M1-11, M1-12, M2-12)."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import Field, field_validator

from .common import Id, Schema

# Same titles and order as services/reporting/report.py
REPORT_SECTIONS = [
    "Executive summary", "Business decision", "Study setup", "Audience definition", "Data provenance",
    "Methodology", "Results", "Segment findings", "Price and scenario analysis", "Objections and motivations",
    "Social simulation", "Recommendations", "Confidence and limitations", "Proposed real-world validation",
    "Technical appendix",
]
SIMULATED_NOTICE = "These are simulated reactions for screening, not a survey of real people."


class ReportClaim(Schema):
    """A sentence with a number in it, and the stored results it comes from (checked by the Trust Agent, M2-12)."""
    text: str
    source_refs: list[Id] = Field(description="AnalysisResult / PersonaFact / run_data ids; empty = unsupported claim")


class ReportSection(Schema):
    number: int = Field(ge=1, le=15)
    title: str
    html: str = ""
    claims: list[ReportClaim] = []


class TrustReview(Schema):
    """The Trust Agent's review of a report (issue #77): a report that fails is shown as not final."""
    passed: bool
    unsupported_claim_rate: Optional[float] = Field(None, description="Share of checked numbers with no stored source")
    failed_checks: list[str] = []
    unsupported_claims: list[dict] = Field([], description="{value, unit, context}; at most 25")
    version: str = Field(description="Trust Agent version")
    reviewed_at: datetime


class Report(Schema):
    id: Id
    study_id: Optional[Id] = None
    run_id: Id
    report_type: Literal["decision_report", "decision_memo"] = "decision_report"
    format: Literal["html", "pdf", "pptx", "xlsx"] = "html"
    storage_location: Optional[str] = None
    sections: list[ReportSection] = []
    simulated_notice: str = SIMULATED_NOTICE
    trust_review: Optional[TrustReview] = Field(None, description="null: not reviewed (reports made before the review "
                                                                  "existed, or the Trust Agent raised an error)")
    created_at: datetime

    @field_validator("sections")
    @classmethod
    def _standard_sections(cls, v):
        if v and [s.title for s in v] != REPORT_SECTIONS:
            raise ValueError(f"a decision report has these 15 sections in order: {REPORT_SECTIONS}")
        return v
