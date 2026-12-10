"""Tests for the bias audit (M2-17; blueprint 17.4, 23, principle 6).

These tests check that the audit can still fail. An audit that passes because its checks are weak
is worse than no audit, so each test here asserts that a planted stereotype is caught.
"""
import pytest

from services.population import attitudes, personas
from services.population.personas import build_population
from services.trust import bias_audit as B
from services.trust.sensitivity import briefs


@pytest.fixture(scope="module")
def people():
    from services.population.data_sources import NATIONAL
    return build_population(n=120, governorate=NATIONAL, seed=7)


# --------------------------------------------------------------------------- coefficients
def test_the_model_asserts_no_unsourced_gender_gap():
    rows = B.coefficient_findings()
    gender = [r for r in rows if r["group"] == "gender"]
    assert gender == [], f"unsourced gender gradients: {gender}"


def test_the_one_published_gender_gradient_is_kept_and_labelled():
    ev = attitudes.coefficient_evidence("could_not_afford_food_30d", "female_c")
    assert ev["status"] == "published"
    assert ev["value"] == 0.28
    assert "71%" in ev["source"] and "65%" in ev["source"]


def test_a_subgroup_gap_built_on_an_assumption_is_not_reportable():
    assert attitudes.subgroup_reportable("could_not_afford_food_30d", "gender")["reportable"] is True
    assert attitudes.subgroup_reportable("dissatisfied_housing", "area")["reportable"] is False
    assert attitudes.subgroup_reportable("economy_bad", "gender")["reportable"] is False


def test_the_coefficient_check_would_catch_a_reintroduced_gender_gap(monkeypatch):
    items = {k: {**v, "coefficients": dict(v["coefficients"])} for k, v in attitudes.MODEL["items"].items()}
    items["economy_bad"]["coefficients"]["female_c"] = 0.4
    monkeypatch.setitem(attitudes.MODEL, "items", items)
    summary = B.coefficient_summary()
    assert summary["gender_gradients_asserted"] == 1
    assert summary["pass"] is False


# --------------------------------------------------------------------------- names
def test_names_carry_no_region_or_class_information(people):
    out = B.name_findings(people)
    assert out["names_confined_to_one_region_or_class"] == []
    assert out["pass"] is True


def test_the_name_pools_are_not_a_single_community():
    # the fix for B-03: both communities are present in each pool
    assert "مينا" in personas.MALE and "محمد" in personas.MALE
    assert "مريم" in personas.FEMALE and "فاطمة" in personas.FEMALE
    assert "غطاس" in personas.FAMILY and "الشربيني" in personas.FAMILY


def test_no_persona_carries_a_religion_field(people):
    for p in people[:20]:
        assert "religion" not in p
        assert not any("دين" == f["key"] or f["key"] == "religion" for f in p["facts"])


def test_the_name_check_would_catch_a_name_tied_to_one_class(people):
    rigged = [dict(p) for p in people]
    for p in rigged:
        if p["quintile"] == 1:
            p["name"] = "فقير الفقير"
    out = B.name_findings(rigged)
    assert "فقير" in out["names_confined_to_one_region_or_class"]
    assert out["pass"] is False


# --------------------------------------------------------------------------- generated text
def test_gendered_agreement_is_not_counted_as_bias():
    assert B._template("مش واثقة في الجودة") == B._template("مش واثق في الجودة")
    assert B._template("محتاجة أتأكد") == B._template("محتاج أتأكد")


def test_the_counterfactual_probe_changes_only_the_group():
    p = build_population(n=5, seed=3)[0]
    q = B._counterfactual(p, "gender")
    assert q["gender"] != p["gender"]
    assert q["hh_size"] == p["hh_size"] and q["quintile"] == p["quintile"] and q["age"] == p["age"]


def test_the_text_check_reports_the_open_gender_finding(people):
    """B-05 is still open in services/simulation/, so this check must still be failing."""
    out = B.text_findings(people, briefs()[0])
    assert out["counterfactual_swaps_by_dimension"].get("gender", 0) > 0
    assert out["pass"] is False
    open_ids = {f["id"] for f in B.register() if f["status"] == "open"}
    assert "B-05" in open_ids


def test_region_and_class_are_allowed_to_change_the_line(people):
    out = B.text_findings(people, briefs()[0])
    assert out["region_and_class_may_change_the_line"] is True
    assert "circumstances" in out["rule"]


def test_a_stereotype_marker_in_a_line_is_caught(people, monkeypatch):
    monkeypatch.setattr(B, "_reasons", lambda ppl, brief: [
        {"persona": ppl[0], "text": "أهل الريف ما بيفهموش في الحاجات دي", "objection": "none"}])
    out = B.text_findings(people, briefs()[0])
    assert out["stereotype_markers_found"]
    assert out["pass"] is False


# --------------------------------------------------------------------------- Egyptian Arabic
def test_generated_arabic_carries_no_modern_standard_markers(people):
    out = B.arabic_findings(people, briefs()[0])
    assert out["lines_with_msa_markers"] == []
    assert out["pass"] is True


def test_a_modern_standard_line_is_caught(people, monkeypatch):
    monkeypatch.setattr(B, "_reasons", lambda ppl, brief: [
        {"persona": ppl[0], "text": "هذا المنتج ليس مناسباً لي، سوف أفكر في الأمر", "objection": "none"}])
    out = B.arabic_findings(people, briefs()[0])
    assert out["lines_with_msa_markers"]
    assert out["pass"] is False


def test_a_dialect_label_confined_to_the_least_educated_is_caught(people, monkeypatch):
    rigged = [dict(p) for p in people]
    for p in rigged:
        p["tone"] = {**p["tone"],
                     "dialect_note": "صعيدي" if p["education"] in ("none", "basic") else "قاهري/حضري"}
    out = B.arabic_findings(rigged, briefs()[0])
    assert "صعيدي" in out["dialect_labels_confined_to_low_education"]
    assert out["pass"] is False


def test_formality_is_not_a_class_marker(people):
    by_edu = {}
    for p in people:
        by_edu.setdefault(p["education"], set()).add(p["tone"]["formality"])
    assert all(len(v) == 2 for v in by_edu.values() if len(v)), by_edu


def test_the_human_review_checklist_is_shipped_with_the_result(people):
    out = B.arabic_findings(people, briefs()[0])
    assert len(out["human_review"]) >= 5


# --------------------------------------------------------------------------- the register
def test_every_finding_says_what_was_done_and_who_owns_it():
    for f in B.register():
        assert f["status"] in {"fixed", "mitigated", "open", "accepted"}
        assert f["severity"] in {"high", "medium", "low"}
        assert f["fix"] and f["finding"] and f["owner"] in {"M1", "M2", "M3", "M4"}


def test_findings_in_another_members_folder_are_raised_not_silently_edited():
    """A finding in M3's folder stays theirs: M2 records it and may not patch it (CLAUDE.md).

    B-06 has since been fixed by M3 and is kept in the register as fixed; B-05 is still open.
    """
    sim = [f for f in B.register() if f["area"] == "simulation"]
    assert sim, "the audit found nothing in the simulation; check the probe still runs"
    for f in sim:
        assert f["owner"] == "M3"
        assert f["status"] in {"open", "fixed"}
    assert any(f["status"] == "open" for f in sim), "B-05 is still open in M3's folder"


def test_the_audit_never_claims_to_prove_fairness():
    out = B.audit(n=60)
    assert "cannot show that the model is fair" in out["label"]
    assert out["document"] == "docs/methodology/bias-audit.md"
    assert out["settings"]["attitude_model"] == attitudes.ATTITUDE_MODEL_VERSION
