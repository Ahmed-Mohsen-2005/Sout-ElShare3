"""Tests for CPI vintage handling (M2-14; blueprint 11.4).

The rules being tested are the five the blueprint sets: the index is documented, only money is
adjusted, the original survives, the adjusted value is separate, and nothing claims that
adjusting for prices updates behaviour.
"""
import pytest

from services.population import cpi
from services.population.data_sources import CPI, inflator
from services.population.personas import build_population


def test_index_card_documents_the_index_and_both_periods():
    card = cpi.index_card("food")
    assert card["base_period"] == CPI["base_fy"]
    assert card["latest_period"] == CPI["latest_fy"]
    assert "CAPMAS" in card["index_name"] or "CPI" in card["index_name"]
    assert card["base_index"] < card["latest_index"]
    assert card["status"] == "derived"
    assert card["method"]


def test_factor_matches_the_published_index_ratio_and_the_carry_forward():
    card = cpi.index_card("overall")
    ratio = card["latest_index"] / card["base_index"]
    assert card["factor"] == round(inflator("overall"), 4)
    # the carry-forward only ever raises the factor above the plain ratio, never lowers it
    assert card["factor"] >= round(ratio, 4) - 1e-9


def test_food_rose_faster_than_the_overall_basket():
    assert cpi.index_card("food")["factor"] > cpi.index_card("overall")["factor"]


def test_every_coicop_group_has_a_card():
    groups = cpi.group_factors()
    assert set(groups) == set(CPI["index"])
    assert all(g["factor"] > 1 for g in groups.values())


@pytest.mark.parametrize("field", ["hh_size", "age", "quintile", "food_share", "probability"])
def test_non_monetary_fields_are_refused(field):
    with pytest.raises(cpi.NotMonetary):
        cpi.adjust(4.0, "overall", field)


def test_unknown_field_is_refused_rather_than_silently_adjusted():
    with pytest.raises(cpi.NotMonetary):
        cpi.adjust(100.0, "overall", "some_new_column")


def test_a_caller_who_knows_it_is_money_can_say_so():
    out = cpi.adjust(100.0, "overall", "deal_value_egp", allow=True)
    assert out["adjusted"] > out["original"]


def test_allow_false_forces_the_refusal_even_for_a_listed_field():
    with pytest.raises(cpi.NotMonetary):
        cpi.adjust(100.0, "overall", "price", allow=False)


def test_the_original_survives_beside_the_adjusted_value():
    out = cpi.adjust(1000.0, "food", "price")
    assert out["original"] == 1000.0
    assert out["original_period"] == CPI["base_fy"]
    assert out["adjusted"] == round(1000.0 * cpi.index_card("food")["factor"], 2)
    assert out["adjusted_period"] == CPI["latest_fy"]
    assert out["adjusted"] != out["original"]


def test_every_adjusted_value_carries_the_behaviour_caveat():
    out = cpi.adjust(1000.0, "overall", "price")
    assert "does not update behaviour" in out["caveat"]
    assert out["index"]["base_period"] == CPI["base_fy"]


def test_persona_money_reports_the_engine_figure_not_a_second_adjustment():
    person = build_population(n=5, seed=3)[0]
    rows = {r["field"]: r for r in cpi.persona_money(person)["rows"]}
    hh = rows["hh_exp_2122"]
    assert hh["original"] == person["hh_exp_2122"]
    # the headline adjusted figure is the persona's own, so the explorer and the persona agree
    assert hh["adjusted"] == person["hh_exp_now"]
    # the single-index result is kept beside it rather than dropped
    assert hh["single_index_adjusted"] != hh["adjusted"]
    assert "food" in hh["method"]


def test_persona_money_shows_food_in_both_vintages():
    person = build_population(n=5, seed=3)[0]
    rows = {r["field"]: r for r in cpi.persona_money(person)["rows"]}
    food = rows["food_now"]
    assert food["adjusted"] == person["food_now"]
    assert round(food["original"] * inflator("food"), 0) == round(person["food_now"], 0)
    assert food["original"] < food["adjusted"]


def test_persona_money_ships_the_index_cards_with_the_numbers():
    person = build_population(n=5, seed=3)[0]
    out = cpi.persona_money(person)
    assert set(out["index_cards"]) == {"overall", "food"}
    assert all("does not update behaviour" in r["caveat"] for r in out["rows"])
