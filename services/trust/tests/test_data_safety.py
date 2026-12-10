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

# ---------------------------------------------------------------- a copy without the repository
def test_ci_runs_every_check_here_so_nothing_is_skipped_on_the_repository():
    assert D.in_repository(), "the tests must run in a git checkout, where every check can run"
    out = D.run()
    assert out["not_run"] == [] and out["repository_present"] is True
    assert all(r["status"] == "pass" for r in out["automated"])


def test_a_deployed_copy_reports_repository_checks_as_not_run_not_failed(monkeypatch, tmp_path):
    # What a container looks like: the code and data, but no .git, .gitignore or docs/.
    monkeypatch.setattr(D, "ROOT", tmp_path)
    assert D.in_repository() is False
    ds01 = D.raw_data_is_not_committed()                       # used to raise FileNotFoundError
    ds09 = D.commercial_use_is_gated()                          # used to fail on the missing doc
    for row in (ds01, ds09):
        assert row["status"] == "not_run" and row["pass"] is False
        assert "CI" in row["found"]["reason"]
    assert ds09["found"]["research_only_sources"], "the registry half still runs without the repo"


def test_a_check_that_did_not_run_is_never_reported_as_passed(monkeypatch):
    monkeypatch.setattr(D, "in_repository", lambda: False)
    out = D.run()
    assert out["failed"] == []
    assert out["not_run"] == ["DS-01", "DS-09"]
    assert out["automated_passed"] is False


def test_a_real_registry_failure_still_fails_without_the_repository(monkeypatch):
    monkeypatch.setattr(D, "in_repository", lambda: False)
    monkeypatch.setattr(D.registry, "load", lambda: {"sources": []})
    assert D.commercial_use_is_gated()["status"] == "fail"


def test_git_missing_is_not_mistaken_for_a_repository(monkeypatch, tmp_path):
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(D, "ROOT", tmp_path)
    monkeypatch.setattr(D, "_git", lambda *a: "__error__ FileNotFoundError: git")
    assert D.in_repository() is False
