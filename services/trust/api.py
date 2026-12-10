"""Trust and validation endpoints (tasks M2-10..M2-13, M2-15; blueprint 15.1).

Mounted by the API service under /api/v1/trust. The logic stays in services/trust/.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.trust import (benchmarks, bias_audit, claims, confidence, dashboard, data_safety,
                            evaluation, human_validation, sensitivity)

router = APIRouter(prefix="/api/v1/trust", tags=["trust"])

# GET /trust/overview, GET /trust/benchmarks and POST /trust/evaluations belong to the versioned
# contract M1 owns (services/api/app/api/v1/trust_reports.py), where they are placeholders that
# name M2-01, M2-09 and M2-10. These paths sit beside them instead of shadowing them; M1 should
# consider pointing the placeholders at dashboard.overview(), benchmarks.split_card() and
# evaluation.run() now that those exist.


class EvaluationBody(BaseModel):
    n: int = Field(400, ge=50, le=2000)
    seed: int = 7
    repeats: int = Field(3, ge=1, le=10)
    store: bool = False


class SensitivityBody(BaseModel):
    n: int = Field(sensitivity.DEFAULT_N, ge=20, le=600)
    engine: str = Field("rules", pattern="^(rules|llm)$")
    seed: int = 7
    category: str = "food"
    store: bool = False



class AuditBody(BaseModel):
    run: dict
    text: str = ""


class SegmentConfidenceBody(BaseModel):
    segment: str
    n: int = Field(..., ge=0)
    subgroup_gap: Optional[float] = None


@router.get("/center")
def overview():
    """Everything the Trust & Validation Center shows (M2-13)."""
    return dashboard.overview()


@router.get("/benchmark-suite")
def benchmark_suite():
    """The hold-out suite and how the split was made (M2-09)."""
    return benchmarks.split_card()


@router.get("/evaluations")
def evaluations():
    """The latest validation result, with real numbers and nothing invented (M2-10)."""
    return evaluation.cached()


@router.get("/evaluations/history")
def evaluation_history():
    return evaluation.history()


@router.post("/evaluations/run")
def run_evaluation(body: EvaluationBody):
    """Re-run the hold-out benchmark. Optionally store the result."""
    return evaluation.run(n=body.n, seed=body.seed, repeats=body.repeats, store=body.store)


@router.get("/sensitivity")
def sensitivity_results():
    """How far the headline moves when nothing that matters changed (M2-15)."""
    return sensitivity.cached()


@router.get("/sensitivity/history")
def sensitivity_history():
    return sensitivity.history()


@router.post("/sensitivity/run")
def run_sensitivity(body: SensitivityBody):
    return sensitivity.run(n=body.n, engine=body.engine, seed=body.seed,
                           category=body.category, store=body.store)


@router.get("/bias-audit")
def bias():
    """Bias audit and Egyptian Arabic review (M2-17)."""
    return bias_audit.audit()


@router.get("/data-safety")
def data_safety_checklist():
    """The data-safety checklist, with the automated items actually run (M2-19)."""
    return data_safety.run()


@router.get("/human-validation")
def human_validation_status():
    """What has, and has not, been checked against real people (M2-18)."""
    return human_validation.status()


@router.get("/human-validation/studies")
def human_studies(split: Optional[str] = None):
    return human_validation.studies(split)


@router.post("/human-validation/studies")
def record_human_study(body: dict):
    try:
        return human_validation.register_study(body)
    except human_validation.StudyError as e:
        raise HTTPException(400, str(e))


@router.get("/human-validation/studies/{study_id}/comparison")
def human_comparison(study_id: int, n: int = 400, seed: int = 7):
    try:
        return human_validation.compare(study_id, n=n, seed=seed)
    except human_validation.StudyError as e:
        raise HTTPException(400, str(e))


@router.get("/human-validation/weak-areas")
def human_weak_areas(n: int = 400):
    return human_validation.weak_areas(n=n)


@router.get("/confidence/rubric")
def rubric():
    """The documented rubric behind every confidence label (M2-11)."""
    return {"rubric": confidence.rubric_card(),
            "ceiling": confidence.ceiling(evaluation.cached())}


@router.get("/confidence/question/{key}")
def question_confidence(key: str):
    return confidence.for_question(key, evaluation.cached())


@router.post("/confidence/segment")
def segment_confidence(body: SegmentConfidenceBody):
    return confidence.for_segment(body.segment, body.n, evaluation.cached(), body.subgroup_gap)


@router.post("/audit")
def audit(body: AuditBody):
    """Trust Agent: check a run, and its report text, against the stored result (M2-12).

    Returns 200 with `passed: false` when a check fails; the caller decides what to do with a
    report that failed, and the Trust Center shows why.
    """
    if not body.run:
        raise HTTPException(400, "A run payload is required")
    return claims.audit(body.run, body.text, evaluation.cached())


@router.get("/model-card")
def model_card():
    from services.population import attitudes
    return attitudes.model_card()
