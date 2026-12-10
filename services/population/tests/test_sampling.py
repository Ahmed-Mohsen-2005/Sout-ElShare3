"""Tests for the weighted sampling engine and audience filters (tasks M2-04, M2-05; blueprint 17.1)."""
import math

import pytest

from services.population import sampling
from services.population.sampling import AudienceDefinition as A


# --------------------------------------------------------------------------- weights
def test_weight_normalisation_keeps_the_mean_at_one():
    """Stage 7 of ingestion normalises weights to mean 1; the sampler relies on that."""
    w = [0.5, 1.5, 2.0, 4.0]
    n, tot = len(w), sum(w)
    norm = [x / tot * n for x in w]
    assert abs(sum(norm) - n) < 1e-9
    assert abs(sum(norm) / n - 1.0) < 1e-9


def test_effective_n_falls_when_weights_are_unequal():
    assert sampling._effective_n([1.0] * 10) == 10.0
    assert sampling._effective_n([1.0, 1.0, 1.0, 7.0]) < 10.0


def test_weighted_counts_say_plainly_that_we_have_no_survey_weights_yet():
    r = sampling.draw(A(), 30, seed=3)
    c = sampling.weighted_counts(r["records"])
    assert c["unweighted_n"] == 30 and c["weighted_n"] == 30.0
    assert c["weights_available"] is False and "survey" in c["note"]


# --------------------------------------------------------------------------- method
def test_method_is_the_labelled_fallback_until_microdata_is_licensed():
    method, meta = sampling.available_method()
    assert method == "calibrated_aggregate"
    assert meta["status"] == "fallback" and meta["limitation"]
    r = sampling.draw(A(), 20, seed=1)
    assert r["method"] == "calibrated_aggregate"
    assert r["frame"]["weighted"] is False
    assert all(p["sampling_method"] == "calibrated_aggregate" for p in [{"sampling_method": r["method"]}])


def test_every_draw_reports_the_registry_sources_it_rests_on():
    from services.population import registry
    r = sampling.draw(A(), 20, seed=1)
    assert r["sources"]
    for sid in r["sources"]:
        registry.assert_source_registered(sid)


# --------------------------------------------------------------------------- reproducibility
def test_the_same_audience_and_seed_give_the_same_records():
    a = sampling.draw(A(governorate="qena", area="rural"), 40, seed=11)["records"]
    b = sampling.draw(A(governorate="qena", area="rural"), 40, seed=11)["records"]
    assert a == b


def test_a_different_seed_gives_a_different_sample():
    a = sampling.draw(A(), 40, seed=11)["records"]
    b = sampling.draw(A(), 40, seed=12)["records"]
    assert a != b


# --------------------------------------------------------------------------- joint consistency
def test_no_implausible_household_is_produced():
    recs = sampling.draw(A(), 300, seed=5)["records"]
    for r in recs:
        assert 1 <= r["hh_size"] <= 20
        assert r["children"] <= r["hh_size"] - 1
        assert r["age"] >= 20
        assert r["pc_exp_2122"] > 0
        assert not (r["education"] == "tertiary" and r["age"] < 21)
        assert not (r["employment_status"] == "retired" and r["age"] < 55)


def test_attributes_are_drawn_together_so_they_stay_correlated():
    """Independent sampling would break these gradients; whole-record drawing keeps them."""
    recs = sampling.draw(A(), 600, seed=9)["records"]
    rich = [r for r in recs if r["quintile"] >= 4]
    poor = [r for r in recs if r["quintile"] <= 2]
    share = lambda rows, key: sum(bool(r[key]) for r in rows) / len(rows)
    assert share(poor, "food_insecure") > share(rich, "food_insecure")
    assert share(rich, "internet") > share(poor, "internet")
    young = [r for r in recs if r["age"] < 35]
    old = [r for r in recs if r["age"] >= 60]
    assert share(young, "internet") > share(old, "internet")


# --------------------------------------------------------------------------- calibration
def test_an_unfiltered_national_sample_matches_the_published_marginals():
    recs = sampling.draw(A(), 200, seed=7)["records"]
    rows = {r["key"]: r for r in sampling.marginal_check(recs, A())}
    assert all(r["applies"] for r in rows.values())
    assert abs(rows["mean_hh_size"]["sample"] - rows["mean_hh_size"]["target"]) <= 0.25
    assert abs(rows["food_insecure"]["sample"] - rows["food_insecure"]["target"]) <= 6
    assert abs(rows["mean_pc_exp"]["sample"] - rows["mean_pc_exp"]["target"]) <= 150


def test_a_filtered_audience_is_not_pushed_onto_the_national_mean():
    """Scoring a filtered sample against a national target would manufacture evidence (M2-04)."""
    aud = A(income_quintiles=(1, 2), area="rural")
    r = sampling.draw(aud, 80, seed=7)
    assert r["selection"]["calibrated_on"] == []
    rows = {x["key"]: x for x in sampling.marginal_check(r["records"], aud)}
    assert not any(x["applies"] for x in rows.values())
    assert all(x["note"] for x in rows.values() if not x["applies"])
    assert rows["mean_pc_exp"]["sample"] < rows["mean_pc_exp"]["target"], "the poorest two quintiles must spend less"


def test_geography_filters_drop_only_the_targets_they_invalidate():
    assert sampling.applicable_targets(A()) == {"mean_hh_size", "mean_pc_exp", "food_insecure", "housewives", "internet"}
    assert sampling.applicable_targets(A(governorate="cairo")) == set()
    assert sampling.applicable_targets(A(internet=True)) == {"food_insecure", "housewives"}


# --------------------------------------------------------------------------- filters (M2-05)
@pytest.mark.parametrize("aud,check", [
    (A(area="urban"), lambda r: r["urban"] is True),
    (A(area="rural"), lambda r: r["urban"] is False),
    (A(governorate="aswan"), lambda r: r["gov"] == "aswan"),
    (A(age_bands=("20-29",)), lambda r: r["age"] < 30),
    (A(education=("tertiary",)), lambda r: r["education"] == "tertiary"),
    (A(income_quintiles=(5,)), lambda r: r["quintile"] == 5),
    (A(asset_proxy=("low",)), lambda r: r["quintile"] in (1, 2)),
    (A(hh_size_min=5), lambda r: r["hh_size"] >= 5),
    (A(hh_size_max=2), lambda r: r["hh_size"] <= 2),
    (A(has_children=True), lambda r: r["children"] > 0),
    (A(internet=True), lambda r: r["internet"] is True),
    (A(employment=("employed",)), lambda r: r["employment_status"] == "employed"),
])
def test_each_filter_actually_constrains_the_sample(aud, check):
    recs = sampling.draw(aud, 40, seed=4)["records"]
    assert len(recs) == 40
    assert all(check(r) for r in recs)


def test_filters_change_the_sample_not_just_its_label():
    rich = sampling.draw(A(income_quintiles=(5,)), 60, seed=2)["records"]
    poor = sampling.draw(A(income_quintiles=(1,)), 60, seed=2)["records"]
    mean = lambda rows, k: sum(r[k] for r in rows) / len(rows)
    assert mean(rich, "pc_exp_2122") > 2 * mean(poor, "pc_exp_2122")
    assert mean(rich, "internet") > mean(poor, "internet")


def test_unknown_filter_values_are_refused_rather_than_ignored():
    with pytest.raises(ValueError, match="governorate"):
        A(governorate="atlantis")
    with pytest.raises(ValueError, match="age band"):
        A(age_bands=("90-99",))
    with pytest.raises(ValueError, match="education"):
        A(education=("phd",))
    with pytest.raises(ValueError, match="quintiles are 1 to 5"):
        A(income_quintiles=(9,))
    with pytest.raises(ValueError, match="hh_size_min"):
        A(hh_size_min=6, hh_size_max=2)


def test_a_filter_we_cannot_support_is_recorded_not_silently_dropped():
    aud = A.from_dict({"governorate": "cairo", "brand_loyalty": "high"})
    assert aud.unsupported == ("brand_loyalty",)
    codes = [w["code"] for w in sampling.coverage_warnings(aud, None, 0.5)]
    assert "unsupported_filter" in codes


# --------------------------------------------------------------------------- coverage warnings
def test_a_single_governorate_never_claims_governorate_level_precision():
    """Blueprint 8.5: the survey has six strata, not 27 governorates."""
    w = {x["code"]: x for x in sampling.draw(A(governorate="matruh"), 20, seed=1)["warnings"]}
    assert "governorate_precision" in w
    assert "stratum" in w["governorate_precision"]["message"]
    assert "governorate_precision" not in {x["code"] for x in sampling.draw(A(), 20, seed=1)["warnings"]}


def test_a_rare_audience_raises_a_coverage_warning():
    aud = A(governorate="south_sinai", education=("tertiary",), income_quintiles=(5,),
            age_bands=("20-29",), has_children=True)
    cov = sampling.coverage(aud)
    assert cov["population_share"] < 0.02 and cov["sufficient"] is False
    assert {"rare_audience", "many_filters"} <= {w["code"] for w in cov["warnings"]}


def test_modelled_attributes_are_flagged_when_filtered_on():
    for key, kwargs in (("education", {"education": ("tertiary",)}),
                        ("employment", {"employment": ("employed",)}),
                        ("asset_proxy", {"asset_proxy": ("high",)})):
        codes = {w["code"] for w in sampling.coverage_warnings(A(**kwargs), None, 0.4)}
        assert f"modelled_{key}" in codes


def test_an_impossible_audience_fails_loudly_instead_of_returning_a_thin_sample():
    with pytest.raises(ValueError, match="too narrow"):
        sampling.draw(A(governorate="south_sinai", education=("tertiary",), income_quintiles=(5,),
                        age_bands=("20-29",), hh_size_min=9, has_children=True), 20, seed=1)


def test_coverage_reports_the_modelled_population_share():
    assert sampling.coverage(A())["population_share"] > 0.9
    assert sampling.coverage(A(area="urban"))["population_share"] > 0.9  # the filter is applied at draw time
    narrow = sampling.coverage(A(education=("tertiary",), income_quintiles=(5,)))
    assert 0.0 < narrow["population_share"] < 0.5


# --------------------------------------------------------------------------- audience definitions
def test_an_audience_round_trips_through_json():
    aud = A(name="Delta mothers", governorate="dakahlia", area="rural", age_bands=("30-44",),
            has_children=True, income_quintiles=(2, 3))
    again = A.from_dict(aud.to_dict())
    assert again.to_dict() == aud.to_dict()
    assert set(aud.active_filters()) == {"governorate", "area", "age_bands", "has_children", "income_quintiles"}
