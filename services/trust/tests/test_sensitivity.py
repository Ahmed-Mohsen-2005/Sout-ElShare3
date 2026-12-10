"""Tests for the sensitivity suite (M2-15; blueprint 7.8, 17.3).

The point of these tests is that the suite cannot report a comfortable answer it did not measure:
a family that was skipped says so, a flip is fatal, and the stored thresholds are the ones the
verdict sentence quotes.
"""
import pytest

from services.trust import sensitivity as S


def _run(label, headline, recommended):
    return {"label": label, "result": {"headline": headline, "recommended": recommended, "gap": 1}}


REF = {"headline": 20.0, "recommended": "Baseline: 10 EGP fee"}


def test_a_tight_family_is_stable():
    fam = S._family([_run("a", 21.0, REF["recommended"]), _run("b", 19.0, REF["recommended"])],
                    REF, "x", "q", "t")
    assert fam["spread_pp"] == 2.0
    assert fam["stable"] is True
    assert "within" in fam["verdict"]


def test_a_wide_family_is_unstable_even_without_a_flip():
    fam = S._family([_run("a", 40.0, REF["recommended"]), _run("b", 19.0, REF["recommended"])],
                    REF, "x", "q", "t")
    assert fam["stable"] is False
    assert fam["recommendation_flips"] == []
    assert "not reliable" in fam["verdict"]


def test_a_flip_is_fatal_however_small_the_spread():
    fam = S._family([_run("a", 20.1, "Lower fee: 5 EGP"), _run("b", 20.0, REF["recommended"])],
                    REF, "x", "q", "t")
    assert fam["spread_pp"] < S.TOLERANCE_PP
    assert fam["recommendation_flips"] == ["a"]
    assert fam["stable"] is False
    assert "inside the noise" in fam["verdict"]


def test_the_verdict_quotes_the_tolerance_actually_used():
    fam = S._family([_run("a", 21.0, REF["recommended"])], REF, "x", "q", "t")
    assert str(S.TOLERANCE_PP) in fam["verdict"]


def test_prompt_variation_is_reported_as_not_run_on_the_rules_engine():
    fams = S.prompt_sensitivity(n=20, engine="rules")
    assert len(fams) == 1
    fam = fams[0]
    assert fam["status"] == "not_run"
    assert fam["stable"] is None          # not True: we did not measure it
    assert fam["spread_pp"] is None
    assert "SES_ENGINE=llm" in fam["verdict"]


def test_prompt_variants_cover_absent_added_and_reworded_text():
    labels = [v[0] for v in S.PROMPT_VARIANTS]
    assert "plain" in labels and "message added" in labels and "message reworded" in labels
    messages = {v[1] for v in S.PROMPT_VARIANTS}
    assert len(messages) >= 3             # including the empty one


def test_briefs_keep_one_offer_and_change_only_the_price():
    a, b = S.briefs()
    changed = {k for k in a if a[k] != b[k]}
    assert changed <= {"scenario_id", "scenario_name", "is_baseline", "list_price", "price"}


def test_a_full_run_reports_every_family_and_never_claims_a_skipped_one_is_stable():
    out = S.run(n=40, engine="rules", store=False)
    families = {f["family"] for f in out["families"]}
    assert {"resampling", "sample size", "calibrated selection", "prompt wording",
            "attitude shares"} <= families
    assert out["headline"]["families_not_run"] == 1
    for f in out["families"]:
        if f["status"] == "not_run":
            assert f["stable"] is None
        else:
            assert isinstance(f["spread_pp"], float) or isinstance(f["spread_pp"], int)
    assert out["headline"]["all_stable"] is False or out["headline"]["families_unstable"] == []
    assert out["settings"]["code_version"] == S.SENSITIVITY_CODE_VERSION
    assert "simulated" in out["label"].lower()


def test_sample_size_family_reports_the_precision_of_the_headline_at_each_n():
    fams = S.sampling_sensitivity(n=40, sizes=(40, 80), seeds=(7, 23))
    size = [f for f in fams if f["family"] == "sample size"][0]
    rows = size["resampling_noise_by_n"]
    assert {r["n"] for r in rows} == {40, 80}
    for r in rows:
        assert r["draws"] == len(S.NOISE_SEEDS)
        assert r["spread_pp"] >= 0
        assert r["sd_before_word_of_mouth_pp"] >= 0
    assert "precision" in size["guidance"]


def test_attitude_shares_are_tested_on_the_benchmark_items():
    from services.trust import benchmarks
    fam = S.attitude_share_sensitivity(n=40, seeds=(7, 23))[0]
    keys = {r["attitude_key"] for r in fam["items"]}
    assert keys == {q["attitude_key"] for q in benchmarks.scorable()}
    assert fam["items"] == sorted(fam["items"], key=lambda r: -r["spread_pp"])


def test_results_are_stored_and_read_back(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "DB", tmp_path / "t.sqlite")
    assert S.latest() is None
    out = S.run(n=40, engine="rules", store=True)
    assert out["sensitivity_result_id"]
    back = S.latest()
    assert back["sensitivity_result_id"] == out["sensitivity_result_id"]
    assert len(S.history()) == 1


def test_cached_prefers_a_stored_result(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "DB", tmp_path / "t.sqlite")
    monkeypatch.setattr(S, "_CACHE", {})
    stored = S.run(n=40, engine="rules", store=True)
    assert S.cached()["sensitivity_result_id"] == stored["sensitivity_result_id"]
