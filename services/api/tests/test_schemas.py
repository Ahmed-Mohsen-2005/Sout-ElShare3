"""M1-02 shared schemas: generated files are current, legacy run output fits the v1 contracts,
and the product rules the schemas encode are enforced."""
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from services.api.app.schemas import (ALL_MODELS, REPORT_SECTIONS, AgentReaction, ConfidenceAssessment, Hypothesis,
                                      Measures, Offer, PersonaFact, ProvenancedValue, Report, ReportSection,
                                      RunVersions, Stability, StructuredResponse)
from services.api.app.schemas import export

ROOT = Path(__file__).resolve().parents[3]
DEMO = json.loads((ROOT / "services" / "api" / "demo_run.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)


def test_generated_openapi_and_typescript_are_up_to_date():
    assert export.main(["--check"]) == 0, "run: python -m services.api.app.schemas.export"


def test_every_model_is_in_openapi_and_typescript():
    doc = export.openapi()
    ts = export.typescript(doc)
    for m in ALL_MODELS:
        assert m.__name__ in doc["components"]["schemas"]
        assert f"export interface {m.__name__} " in ts


# ------------------------------------------------ the current engine's output already fits the contracts
def test_legacy_persona_facts_fit():
    for p in DEMO["personas"]:
        for f in p["facts"]:
            PersonaFact.model_validate(f)


def test_legacy_scenario_outputs_fit():
    offer_fields = set(Offer.model_fields)
    for v in DEMO["variants"]:
        s = v["summary"]
        Measures.model_validate(s["measures"])
        ConfidenceAssessment.model_validate(s["confidence"])
        Stability.model_validate(s["stability"])
        Offer.model_validate({k: x for k, x in v["brief"].items() if k in offer_fields})
    RunVersions.model_validate(DEMO["versions"])


def test_report_sections_match_the_report_builder():
    from services.reporting.report import build_report
    html = build_report(DEMO)
    for i, title in enumerate(REPORT_SECTIONS, 1):
        assert f"<h2>{i}. {title}</h2>" in html


# ------------------------------------------------ product rules
def _measure(value, status):
    return {"value": value, "status": status, "method": "test"}


def test_actual_purchases_cannot_be_invented():
    ok = dict(interest_pct=_measure(40, "derived"), stated_intent_pct=_measure(20, "derived"),
              modelled_conversion_pct=_measure(6, "assumption"), actual_purchases=_measure(None, "missing"))
    Measures.model_validate(ok)
    with pytest.raises(ValidationError):
        Measures.model_validate({**ok, "actual_purchases": _measure(12, "missing")})
    with pytest.raises(ValidationError):
        Measures.model_validate({**ok, "actual_purchases": _measure(None, "derived")})
    with pytest.raises(ValidationError):
        Measures.model_validate({**ok, "modelled_conversion_pct": _measure(6, "published")})


def test_provenance_status_is_closed():
    with pytest.raises(ValidationError):
        ProvenancedValue(value=1, status="guess", method="x")
    with pytest.raises(ValidationError):
        PersonaFact(key="age", label="age", value=40, status="assumption")  # source is mandatory


def test_unknown_fields_are_rejected():
    with pytest.raises(ValidationError):
        ConfidenceAssessment(label="moderate", points=3, reasons=[], rubric="v1", colour="green")


def test_confidence_label_is_one_of_three():
    with pytest.raises(ValidationError):
        ConfidenceAssessment(label="very high", points=9, reasons=[], rubric="v1")


def test_hypotheses_are_always_labelled_proposed():
    assert Hypothesis(text="Lower fees raise intent in rural areas").label == "proposed hypothesis"
    with pytest.raises(ValidationError):
        Hypothesis(text="x", label="fact")


def test_reaction_keeps_numbers_and_language_apart():
    sr = StructuredResponse(interest_score=0.7, intent=4, stated_purchase_intent="interested",
                            willingness_to_pay={"value": 8, "method": "bisection on the rules utility"},
                            objections=["none"], evidence_status="rules_generated")
    assert sr.willingness_to_pay.calibration_status == "uncalibrated"
    r = AgentReaction(id="r1", run_id="run1", scenario_id="S0", persona_id="A-001", round_number=0,
                      structured_response=sr, generated_explanation="سعر معقول، أكيد هجرب.", explanation_engine="rules")
    assert "generated_explanation" not in r.structured_response.model_dump()
    with pytest.raises(ValidationError):
        StructuredResponse(interest_score=1.4, intent=4, stated_purchase_intent="interested", evidence_status="rules_generated")
    with pytest.raises(ValidationError):  # WTP without a method is not allowed (blueprint 10.2)
        StructuredResponse(interest_score=0.5, intent=3, stated_purchase_intent="maybe",
                           willingness_to_pay={"value": 8}, evidence_status="model_generated")


def test_report_has_the_15_sections_in_order():
    secs = [ReportSection(number=i, title=t) for i, t in enumerate(REPORT_SECTIONS, 1)]
    Report(id="rep1", run_id="run1", sections=secs, created_at=NOW)
    with pytest.raises(ValidationError):
        Report(id="rep1", run_id="run1", sections=list(reversed(secs)), created_at=NOW)
