"""Persona engine v2 (task M2-06; blueprint 7.2, 11.3)."""
import pytest

from services.population import attitudes as attitudes_model
from services.population.personas import (assert_no_sensitive_attributes, build_audience,
                                          build_population, provenance_summary)
from services.population.sampling import AudienceDefinition as A

PEOPLE = build_population(n=60, governorate="egypt", seed=7)


def test_personas_carry_synthetic_ids_and_names_only():
    for p in PEOPLE:
        assert p["id"].startswith("A-")
        assert "source_record" not in p, "no pointer back to a source record reaches a persona"
        assert p["name"] and " " in p["name"]


def test_every_field_has_provenance_or_an_explicit_uncertain_label():
    """The acceptance criterion of M2-06, enforced."""
    for p in PEOPLE:
        for f in p["facts"]:
            assert f["status"] in ("published", "derived", "assumption")
            assert f["layer"] in ("observed", "derived", "modelled", "generated")
            assert f["confidence"] in ("high", "medium", "low")
            assert f["source"], f"{f['key']} has no source"
            if f["missing"]:
                assert "not available" in f["source"].lower() or "no source" in f["source"].lower()


def test_observed_derived_and_generated_wording_are_kept_apart():
    p = PEOPLE[0]
    layers = {f["key"]: f["layer"] for f in p["facts"]}
    assert layers["gov"] == "observed"
    assert layers["pc"] == "derived"
    assert layers["name"] == "generated", "a generated name is never evidence"
    assert layers["tone"] == "generated"
    summary = provenance_summary(PEOPLE)
    assert set(summary["layer_counts"]) >= {"observed", "derived", "modelled", "generated"}
    assert sum(summary["layer_shares"].values()) == pytest.approx(1.0, abs=0.01)


def test_missing_data_is_shown_not_hidden():
    missing = [f for f in PEOPLE[0]["facts"] if f["missing"]]
    assert missing, "a persona must say what we do not know about it"
    assert any(f["key"] == "brand_history" for f in missing)


def test_no_sensitive_attribute_is_ever_inferred():
    """Blueprint 7.2: never infer a sensitive personal attribute from a weak proxy."""
    for p in PEOPLE:
        assert assert_no_sensitive_attributes(p)
        assert not (set(p) & attitudes_model.SENSITIVE)
    bad = dict(PEOPLE[0], religiosity="high")
    with pytest.raises(ValueError, match="sensitive attributes"):
        assert_no_sensitive_attributes(bad)


def test_both_price_vintages_are_kept(): 
    """Blueprint 11.4: preserve the original value next to the adjusted one."""
    p = PEOPLE[0]
    assert p["hh_exp_2122"] > 0 and p["hh_exp_now"] > p["hh_exp_2122"]
    keys = {f["key"] for f in p["facts"]}
    assert {"exp", "exp_2122"} <= keys


def test_economic_and_household_attributes_stay_consistent_within_a_persona():
    for p in PEOPLE:
        assert p["hh_exp_2122"] == round(p["pc_exp_2122"] * p["hh_size"]) or abs(
            p["hh_exp_2122"] - p["pc_exp_2122"] * p["hh_size"]) <= p["hh_size"]
        assert 0.28 <= p["food_share"] <= 0.52
        assert p["children"] < p["hh_size"]


def test_the_same_seed_rebuilds_the_same_population():
    again = build_population(n=60, governorate="egypt", seed=7)
    assert [p["id"] for p in again] == [p["id"] for p in PEOPLE]
    assert [p["name"] for p in again] == [p["name"] for p in PEOPLE]
    assert [p["attitudes"]["economy_bad"]["answer"] for p in again] == \
           [p["attitudes"]["economy_bad"]["answer"] for p in PEOPLE]


def test_building_an_audience_returns_its_sampling_metadata():
    people, meta = build_audience(A(governorate="dakahlia", area="rural", age_bands=("30-44",)), n=25, seed=3)
    assert len(people) == 25
    assert meta["method"] == "calibrated_aggregate"
    assert meta["audience"]["governorate"] == "dakahlia"
    assert meta["counts"]["unweighted_n"] == 25
    assert any(w["code"] == "governorate_precision" for w in meta["warnings"])
    assert all(p["age_band"] == "30-44" and not p["urban"] for p in people)


# --------------------------------------------------------------------- attitudes (M2-06)
def test_attitudes_are_labelled_modelled_not_observed():
    for key, a in PEOPLE[0]["attitudes"].items():
        assert a["status"] == "modelled"
        assert 0.0 <= a["p"] <= 1.0
        assert isinstance(a["answer"], bool)


def test_the_attitude_model_card_explains_every_intercept():
    card = attitudes_model.model_card()
    assert card["version"] == attitudes_model.ATTITUDE_MODEL_VERSION
    assert card["price_pressure"]["beta"] == 1.0
    kinds = {i["intercept_kind"] for i in card["items"]}
    assert kinds == {"anchored", "prior"}
    for item in card["items"]:
        assert item["method"], f"{item['key']} must say where its intercept came from"
        if item["intercept_kind"] == "anchored":
            assert item["anchor_value"] is not None
    assert "never fitted on hold-out" in card["tuning_rule"]


def test_price_pressure_carries_a_2022_anchor_forward():
    from services.population.data_sources import AB
    card = {i["key"]: i for i in attitudes_model.model_card()["items"]}
    anchor = AB["anchors_2022"]["economy_bad_or_very_bad_2022"]
    assert card["economy_bad"]["national_prior"] > anchor, \
        "prices rose between 2022 and now, so reported hardship should be predicted higher"
    assert card["uninterested_in_politics"]["national_prior"] == pytest.approx(
        AB["anchors_2022"]["uninterested_in_politics_2022"], abs=0.01), \
        "a non-economic item gets no price-pressure shift"


def test_attitudes_move_in_the_direction_the_coefficients_declare():
    poor = [p for p in PEOPLE if p["quintile"] <= 2 and p["food_insecure"]]
    rich = [p for p in PEOPLE if p["quintile"] >= 4 and not p["food_insecure"]]
    assert poor and rich
    mean = lambda rows, k: sum(r["attitudes"][k]["p"] for r in rows) / len(rows)
    assert mean(poor, "economy_bad") > mean(rich, "economy_bad")
    assert mean(poor, "could_not_afford_food_30d") > mean(rich, "could_not_afford_food_30d")
    assert mean(poor, "economy_will_improve") < mean(rich, "economy_will_improve")


def test_the_hold_out_items_are_not_in_the_construction_data():
    """The benchmark only means something if construction never saw the 2025 answers (M2-09)."""
    from services.population.data_sources import AB
    for leaked in ("economy_bad_2025", "top_issue_cost_of_living_2025"):
        assert leaked not in AB
    assert set(AB["anchors_2022"]) - {"_source"} == {
        "economy_bad_or_very_bad_2022", "economy_top_challenge_2022",
        "considered_emigration_2022", "uninterested_in_politics_2022"}


# --------------------------------------------------------------------- state variables
def test_consumer_state_variables_carry_their_estimation_method():
    state = attitudes_model.consumer_state(PEOPLE[0])
    assert set(state) == {"price_sensitivity", "trust_propensity", "convenience_preference",
                          "quality_priority", "category_familiarity", "brand_familiarity", "awareness"}
    for v in state.values():
        assert 0.0 <= v["value"] <= 1.0
        assert v["status"] == "assumption" and "base" in v["method"]


def test_tone_settings_affect_wording_only():
    t = attitudes_model.tone(PEOPLE[0])
    assert t["language"] == "egyptian_arabic"
    assert "never a computed number" in t["method"]
