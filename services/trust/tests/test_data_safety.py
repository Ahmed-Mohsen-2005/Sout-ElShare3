"""Tests for the data-safety checks (M2-19; blueprint 11.3, 16.2, 25)."""
import pytest

from services.trust import data_safety as D


def test_every_automated_check_passes_on_this_repository():
    out = D.run()
    assert out["automated_passed"], out["failed"]


def test_restricted_microdata_is_not_committed():
    row = D.raw_data_is_not_committed()
    assert row["found"]["tracked_files_under_data_raw"] == []
    assert row["found"]["gitignored"] is True


def test_an_unapproved_source_is_refused_by_the_gate():
    row = D.unapproved_sources_cannot_be_used()
    assert row["found"]["pending"], "there should still be pending microdata sources to test with"
    assert row["found"]["refused_by_the_gate"] == row["found"]["pending"]


def test_no_persona_carries_an_identifier_or_a_pointer_to_a_source_record():
    row = D.no_identifier_reaches_a_persona(n=40)
    assert row["found"]["identifier_like_keys_on_personas"] == []
    assert row["found"]["agent_ids_synthetic"] is True
    assert row["found"]["example_agent_id"].startswith("A-")


def test_the_identifier_check_would_catch_a_planted_identifier(monkeypatch):
    from services.trust import data_safety
    real = data_safety.build_population

    def planted(**kw):
        people = real(**kw)
        for p in people:
            p["respondent_id"] = "HH-000123"
        return people

    monkeypatch.setattr(data_safety, "build_population", planted)
    row = D.no_identifier_reaches_a_persona(n=20)
    assert row["pass"] is False
    assert "respondent_id" in row["found"]["identifier_like_keys_on_personas"]


def test_every_exported_persona_is_labelled_simulated():
    assert D.exports_are_labelled_simulated(n=12)["pass"] is True


def test_sensitive_attributes_never_reach_a_persona():
    row = D.sensitive_attributes_are_never_inferred()
    assert row["found"]["sensitive_keys_found_on_personas"] == []
    assert row["found"]["forbidden_count"] >= 10


def test_a_green_run_is_not_a_sign_off():
    out = D.run()
    assert out["manual_outstanding"], "the manual items must never silently become done"
    assert "not a sign-off" in out["label"]
    assert any(m["id"] == "DS-13" for m in out["manual"])     # legal review before commercial use


def test_every_manual_item_names_an_owner_and_a_status():
    for m in D.MANUAL_ITEMS:
        assert m["owner"] in {"M1", "M2", "M3", "M4"}
        assert m["status"] and m["check"]
