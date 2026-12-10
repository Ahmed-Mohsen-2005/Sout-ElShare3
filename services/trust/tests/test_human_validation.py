"""Tests for the human validation loop (M2-18; blueprint 7.8, 5.3 point 8).

Each test is about something the loop must refuse, because the value of this module is entirely
in what it will not let a future run do.
"""
import pytest

from services.trust import human_validation as H


def study(**over):
    base = {
        "question_key": "could_not_afford_food_30d",
        "question_text": "During the last 30 days, were you unable to afford enough food?",
        "instrument": "single yes/no question, Egyptian Arabic, read aloud",
        "recruitment": "quota sample recruited by a licensed field agency in Dakahlia",
        "approval_reference": "SES-ETH-2026-01",
        "consent_statement": "participants were told the answers feed a simulation and consented",
        "sample_description": "60 adults, Dakahlia, urban and rural quota",
        "fieldwork_start": "2026-01-10", "fieldwork_end": "2026-01-18",
        "method": "face to face", "n": 60, "split": "validation", "observed": 0.58,
    }
    return {**base, **over}


@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "DB", tmp_path / "hv.sqlite")


def test_nothing_is_claimed_before_a_study_exists():
    s = H.status()
    assert s["studies_recorded"] == 0
    assert "no human study has been run" in s["state"]
    assert s["comparisons_available"] is False


@pytest.mark.parametrize("field", ["approval_reference", "consent_statement", "recruitment",
                                   "fieldwork_start", "method", "sample_description"])
def test_a_study_without_its_provenance_is_refused(field):
    with pytest.raises(H.StudyError) as e:
        H.register_study(study(**{field: ""}))
    assert field in str(e.value)


def test_respondent_level_data_is_refused():
    with pytest.raises(H.StudyError) as e:
        H.register_study(study(responses=[{"answer": 1}, {"answer": 0}]))
    assert "respondent-level" in str(e.value)


def test_an_identifier_column_is_refused():
    with pytest.raises(H.StudyError):
        H.register_study(study(respondent_phone="010..."))


def test_a_question_the_model_does_not_have_is_refused():
    with pytest.raises(H.StudyError) as e:
        H.register_study(study(question_key="favourite_colour"))
    assert "not a modelled attitude" in str(e.value)


def test_a_tiny_study_is_refused():
    with pytest.raises(H.StudyError):
        H.register_study(study(n=12))


def test_an_unknown_split_is_refused():
    with pytest.raises(H.StudyError):
        H.register_study(study(split="whatever"))


def test_a_recorded_study_carries_its_own_margin_of_error():
    row = H.register_study(study())
    assert row["study_id"]
    assert 8 < row["margin_of_error_points"] < 16    # 60 people is a wide interval, and it says so
    assert "never mixed with simulated output" in row["label"]


def test_the_split_cannot_be_changed_after_the_fact():
    row = H.register_study(study(split="test"))
    stored = H.get(row["study_id"])
    assert stored["split"] == "test"
    # there is no API that moves a study between splits
    assert not any(name for name in dir(H) if "move" in name or "reassign" in name)


def test_the_test_split_cannot_be_read_without_opening_it():
    row = H.register_study(study(split="test"))
    with pytest.raises(H.StudyError) as e:
        H.compare(row["study_id"], n=60)
    assert "read once" in str(e.value) or "open_test_set" in str(e.value)


def test_opening_the_test_set_needs_a_reason_and_is_audited():
    row = H.register_study(study(split="test"))
    with pytest.raises(H.StudyError):
        H.open_test_set(row["study_id"], reason="")
    H.open_test_set(row["study_id"], reason="final evaluation before the client report")
    log = H.audit_log()
    assert log[0]["action"] == "test_set_opened"
    assert "final evaluation" in log[0]["reason"]


def test_the_test_set_cannot_be_opened_twice():
    row = H.register_study(study(split="test"))
    H.open_test_set(row["study_id"], reason="final evaluation before the client report")
    with pytest.raises(H.StudyError) as e:
        H.open_test_set(row["study_id"], reason="just one more look at it")
    assert "already been opened" in str(e.value)


def test_weak_areas_never_reads_an_unopened_test_study():
    H.register_study(study(split="validation"))
    held = H.register_study(study(split="test", observed=0.4))
    out = H.weak_areas(n=60)
    assert out["studies_compared"] == 1
    assert held["study_id"] in out["test_studies_held"]


def test_a_comparison_keeps_the_two_sides_apart():
    row = H.register_study(study())
    out = H.compare(row["study_id"], n=120)
    assert out["human"]["observed"] == 0.58
    assert out["human"]["approval_reference"] == "SES-ETH-2026-01"
    assert 0 <= out["simulated"]["predicted"] <= 1
    assert isinstance(out["gap_points"], float)
    assert out["simulated"]["attitude_model"]
    assert "not evidence about Egypt" in out["label"]


def test_a_subgroup_comparison_carries_the_reportability_flag():
    row = H.register_study(study(subgroups=[{"group": "gender", "level": "female",
                                             "observed": 0.62, "n": 31}]))
    out = H.compare(row["study_id"], n=120)
    sg = out["subgroups"][0]
    assert sg["scored"] is True
    assert "reportable_as_a_group_finding" in sg


def test_a_malformed_subgroup_row_is_refused():
    with pytest.raises(H.StudyError):
        H.register_study(study(subgroups=[{"group": "gender", "observed": 0.62}]))
