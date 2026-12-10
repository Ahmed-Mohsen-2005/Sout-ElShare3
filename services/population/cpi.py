"""CPI vintage handling (task M2-14; blueprint 11.4).

HIECS 2021/22 money is 2021/22 money. Between then and now Egyptian prices roughly tripled, so a
household's expenditure in the source is not what it spends today. We adjust it, and the rules
blueprint 11.4 sets are all enforced here rather than left to whoever writes the next feature:

  1. the index and the base period are documented and shown;
  2. adjustment applies only to monetary fields;
  3. the original value is preserved;
  4. the adjusted value is stored separately;
  5. nothing implies that inflation adjustment updates behaviour.

Point 5 is the one that matters most and is easiest to forget. Multiplying a 2021/22 food budget
by 2.68 says what that basket costs today. It does not say the household still buys that basket:
people substitute, cut back and go without, and this adjustment models none of that. Every
adjusted value carries that sentence with it.
"""
from __future__ import annotations

from services.population.data_sources import CPI, inflator

# Fields the adjustment may touch. Anything else raises: an age, a household size or a share is
# not money, and multiplying it by a price index is a bug, not a conversion.
MONETARY_FIELDS = {
    "pc_exp_2122", "hh_exp_2122", "total_exp_month", "food_exp_month", "cat_budget",
    "price", "list_price", "reference_price", "unit_cost", "revenue", "income", "wtp_egp",
}


CAVEAT = ("Adjusting a 2021/22 value by the price index says what that basket costs today. It does "
          "not say the household still buys it: inflation adjustment does not update behaviour "
          "(blueprint 11.4).")


class NotMonetary(ValueError):
    """Raised when something tries to inflation-adjust a field that is not money."""


def index_card(group: str = "overall") -> dict:
    """The index and base period behind every adjusted number (blueprint 11.4 point 1)."""
    base, latest = CPI["index"][group]
    return {
        "group": group,
        "index_name": CPI["_source"]["name"],
        "index_url": CPI["_source"].get("url", ""),
        "base_period": CPI["base_fy"],
        "base_index": base,
        "latest_period": CPI["latest_fy"],
        "latest_index": latest,
        "carry_forward_months": CPI["months_after_latest_fy_mid"],
        "carry_forward_yoy": CPI["latest_yoy"],
        "factor": round(inflator(group), 4),
        "status": "derived",
        "method": "latest index / base index, carried forward from the latest published annual "
                  "index at the latest published year-on-year rate",
    }


def adjust(value: float, group: str = "overall", field: str = "", allow: bool | None = None) -> dict:
    """Adjust one monetary value, keeping the original beside it.

    `field` is checked against the monetary list; pass `allow=True` only for a value you know is
    money and whose name is not in the list, and `allow=False` to force the refusal in a test.
    """
    refuse = (allow is False) or (allow is None and field not in MONETARY_FIELDS)
    if refuse:
        raise NotMonetary(
            f"{field!r} is not a monetary field; a price index may only be applied to money "
            "(blueprint 11.4). Add it to cpi.MONETARY_FIELDS if it really is money.")
    card = index_card(group)
    return {
        "original": round(value, 2),
        "original_period": card["base_period"],
        "adjusted": round(value * card["factor"], 2),
        "adjusted_period": card["latest_period"],
        "factor": card["factor"],
        "cpi_group": group,
        "index": {k: card[k] for k in ("index_name", "base_period", "base_index",
                                       "latest_period", "latest_index", "carry_forward_yoy")},
        "status": "derived",
        "caveat": CAVEAT,
    }


def persona_money(persona: dict) -> dict:
    """Both vintages of every money field on a persona, for the Population Explorer.

    The household total is not simply the overall index applied to the 2021/22 total: the persona
    engine splits the household budget into food and non-food and applies each group's own index,
    because food prices rose much faster than the overall basket. `persona_money` reports the
    engine's own figure (`hh_exp_now`) as the adjusted value, with the single-index result beside
    it so the difference is visible rather than hidden.
    """
    rows = []
    if "pc_exp_2122" in persona:
        rows.append({"field": "pc_exp_2122", "label": "Per-capita monthly expenditure",
                     **adjust(persona["pc_exp_2122"], "overall", "pc_exp_2122")})
    if "hh_exp_2122" in persona and "hh_exp_now" in persona:
        single = adjust(persona["hh_exp_2122"], "overall", "hh_exp_2122")
        rows.append({**single, "field": "hh_exp_2122", "label": "Household monthly expenditure",
                     "adjusted": round(persona["hh_exp_now"], 2),
                     "factor": round(persona["hh_exp_now"] / persona["hh_exp_2122"], 4)
                               if persona["hh_exp_2122"] else None,
                     "cpi_group": "food + overall (budget split)",
                     "method": "food share at this spending level adjusted by the food index, the "
                               "rest by the overall index",
                     "single_index_adjusted": single["adjusted"]})
    if "food_now" in persona:
        rows.append({"field": "food_now", "label": "Monthly food spending",
                     "original": round(persona["food_now"] / inflator("food"), 2),
                     "original_period": CPI["base_fy"],
                     "adjusted": round(persona["food_now"], 2),
                     "adjusted_period": CPI["latest_fy"],
                     "factor": round(inflator("food"), 4), "cpi_group": "food",
                     "status": "derived",
                     "caveat": CAVEAT})
    return {"rows": rows, "index_cards": {g: index_card(g) for g in ("overall", "food")},
            "note": "the source value and the adjusted value are both kept on the persona "
                    "(hh_exp_2122 and hh_exp_now)"}


def group_factors() -> dict:
    """Every COICOP group's factor, for the Trust Center."""
    return {g: index_card(g) for g in CPI["index"]}
