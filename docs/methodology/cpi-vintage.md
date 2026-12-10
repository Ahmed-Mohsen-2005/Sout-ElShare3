# Price vintages: 2021/22 money and today's money

Task M2-14. Blueprint 11.4. Code: `services/population/cpi.py`, tests in
`services/population/tests/test_cpi.py`.

## The problem

Our spending evidence is HIECS 2021/22. Egyptian prices have risen steeply since the fieldwork,
so an expenditure figure taken from that survey is not what the same household spends now. If we
printed the survey figure as a current budget the whole simulation would be wrong by a factor of
two to three, and if we quietly multiplied it the user could not tell which vintage they were
looking at.

So every money figure in the product exists in two vintages, and both are shown.

## The index

| Field | Value |
| --- | --- |
| Index | CAPMAS Annual CPI bulletin, fiscal-year indices (base FY2018/19 = 100), as tabulated in EGYMOD Table 3.3 |
| Base period | 2021/22 (the HIECS wave) |
| Latest period | 2025/26 (estimate) |
| Carry-forward | 11 months beyond the mid-point of the latest published fiscal year, at the latest published year-on-year rate (12.7%) |
| Data file | `data/processed/cpi.json`; registry entry `cpi_capmas` |

The carry-forward is the only modelled part: published annual indices stop before today, so the
last stretch is extrapolated at the published year-on-year rate. It is labelled `derived`, the
number of months and the rate are both on the index card, and the card is returned with every
adjusted value (`GET /api/v1/population/cpi`, and `money.index_cards` on every persona preview).

## Group factors

COICOP groups move at very different rates, so we do not use one factor for everything.

| Group | 2021/22 index | Latest index | Factor |
| --- | --- | --- | --- |
| food | 116.3 | 312.1 | x2.99 |
| overall | 121.0 | 276.6 | x2.55 |
| clothing | 111.2 | 222.2 | x2.23 |
| housing | 117.7 | 209.1 | x1.98 |
| furnishings | 109.6 | 250.0 | x2.55 |
| health | 121.1 | 259.3 | x2.39 |
| transport | 126.2 | 300.2 | x2.65 |
| communication | 104.2 | 128.1 | x1.37 |
| recreation | 137.0 | 367.7 | x2.99 |
| education | 190.4 | 296.9 | x1.74 |
| restaurants | 122.5 | 330.8 | x3.01 |
| misc | 121.0 | 242.1 | x2.23 |

Food has risen far faster than the basket as a whole. That gap is the reason the household total
is not adjusted with a single factor: the persona engine splits the 2021/22 household budget into
food and non-food at the Engel-curve food share for that spending level, adjusts each part with
its own group index, and adds them. `cpi.persona_money()` reports that figure as the adjusted
household total and keeps the single-index result beside it under `single_index_adjusted`, so the
difference is visible instead of hidden.

## The five rules, and where each is enforced

1. **The index and base period are documented and shown.** `cpi.index_card()` carries the index
   name, its URL, both periods, both index values, the carry-forward and the method sentence.
   Every adjusted value embeds a copy under `index`.
2. **Only monetary fields are adjusted.** `cpi.adjust()` checks the field name against
   `cpi.MONETARY_FIELDS` and raises `cpi.NotMonetary` otherwise. A household size, an age, a
   quintile or a probability multiplied by a price index is a bug, so it fails loudly rather than
   producing a plausible-looking number. A caller with a money field under a new name passes
   `allow=True` deliberately; there is no silent path.
3. **The original value is preserved.** Personas keep `pc_exp_2122` and `hh_exp_2122` alongside
   `hh_exp_now`, `food_now` and `cat_budget`, and the persona fact list shows both the 2021/22
   household figure and the current one as separate rows.
4. **The adjusted value is stored separately.** Nothing overwrites a source figure in place. The
   `_2122` suffix and the `_now` suffix are the contract.
5. **Inflation adjustment does not update behaviour.** Every adjusted value carries
   `cpi.CAVEAT` verbatim.

## Rule 5 in full, because it is the one that gets forgotten

Multiplying a 2021/22 food budget by 2.99 says what that 2021/22 basket costs today. It does not
say the household still buys that basket. Real households facing these price rises substitute
cheaper goods, buy smaller packs, cut quantities and go without. None of that is modelled by a
price index.

What that means in practice:

- An adjusted household budget is an upper bound on what the household would need to keep its old
  consumption, not a statement of what it spends.
- Willingness-to-pay and conversion effects do not come from this module. They come from the
  attitude and simulation models, which take price pressure as an input
  (`attitudes.price_pressure()`), not as a budget.
- Any figure in a report that compares an adjusted budget with a current price must say both the
  vintage and this caveat. The Trust Agent (`services/trust/claims.py`) checks that money claims
  trace to stored values, and the confidence rubric
  ([confidence.md](confidence.md)) lowers confidence when the money evidence is more than one wave old.

## Updating the index

Edit `data/processed/cpi.json`: add the newer fiscal-year index values per group, update
`latest_fy`, `months_after_latest_fy_mid` and `latest_yoy`, then run
`python -m services.population.registry --write-checksums` and `python -m pytest -q`. No code
changes are needed, and the data-dictionary entry in
[data-dictionary.md](data-dictionary.md) lists the fields.
