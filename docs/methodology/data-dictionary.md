# Data dictionary (task M2-02)

Owner: M2. One section per dataset. Variables in a **published aggregates** section are the
figures we read out of a report. Variables in a **microdata** section are the column contract the
ingestion pipeline enforces (`services/population/ingestion/spec.py`); they are filled in from the
publisher's codebook the day access is granted.

Status values used throughout the product: `published` (copied from a published table),
`derived` (computed by us from published numbers, method given), `assumption` (a modelling choice).

---

## 1. HIECS 2021/22 published aggregates - `data/processed/hiecs.json`

Source: CAPMAS HIECS 2021/22 as published in the UNU-WIDER EGYMOD v1.0 country report, section 3.

| Variable | Meaning | Unit | Status |
|---|---|---|---|
| `mean_monthly_hh_exp` | Mean monthly household expenditure | EGP, 2021/22 prices | published |
| `median_monthly_hh_exp` | Median monthly household expenditure | EGP, 2021/22 prices | published |
| `mean_hh_size` | Mean household size | persons | published |
| `food_share_national` | Food share of household expenditure, national | share | published |
| `food_share_metro`, `food_share_frontier` | Same, metropolitan and frontier strata | share | published |
| `poverty_headcount` | National poverty headcount ratio | share | published |
| `pc_exp_national` | Mean per-capita monthly expenditure | EGP, 2021/22 | published |
| `pc_exp_by_stratum` | Mean per-capita monthly expenditure by HIECS stratum | EGP, 2021/22 | published |

Strata: `metropolitan`, `lower_urban`, `lower_rural`, `upper_urban`, `upper_rural`, `frontier`.
A governorate is mapped to a stratum in `data/processed/governorates.json` (`hiecs_region`), and
`services/population/data_sources.py::stratum` combines it with urban/rural.

## 2. Census 2017 - `data/processed/governorates.json`

| Variable | Meaning | Status |
|---|---|---|
| `population_2017` | Governorate population, Census 2017 | published |
| `urban_share` | Share of the governorate's population living in urban areas | published |
| `hiecs_region` | Which HIECS stratum family the governorate belongs to | derived |
| `name`, `name_ar`, `capital_ar` | Labels | published |

## 3. Consumer price indices - `data/processed/cpi.json`

| Variable | Meaning | Status |
|---|---|---|
| `index[group]` | `[base FY2021/22 index, latest FY index]` for a COICOP group | published / estimated latest |
| `latest_yoy` | Latest published year-on-year inflation | published |
| `months_after_latest_fy_mid` | Months carried forward past the latest annual index | assumption |
| `base_fy`, `latest_fy` | Base and latest fiscal year labels | published |

Use: `inflator(group) = index[latest] / index[base] * (1 + latest_yoy) ** (months/12)`, status
`derived`. Applied **only** to monetary fields; see [cpi-vintage.md](cpi-vintage.md).

## 4. Arab Barometer Wave VII (Egypt) - `data/processed/arab_barometer.json`

Published national percentages used in **persona construction**. These can never be benchmark
hold-outs (`docs/methodology/benchmarks.md`).

| Variable | Question, in short | Status |
|---|---|---|
| `ran_out_of_food_2022` | Ran out of food before having money to buy more | published |
| `ran_out_women_2022`, `ran_out_men_2022` | Same, by gender | published |
| `worry_food_2022` | Worried about running out of food | published |
| `women_housewives_2022`, `women_employed_2022` | Women's main activity | published |
| `no_internet_2022`, `no_internet_2025` | Does not use the internet | published |
| `news_tv_2025`, `news_social_2025` | Main source of news | published |

## 5. Arab Barometer Wave IX (Egypt) hold-out - `data/processed/benchmarks/ab9_egypt_holdout.json`

The benchmark suite. One entry per question with the published national percentage, the printed
wording, the page, the precision (`exact` or `approximate`), and whether the simulation is
expected to be able to answer it. **Never read by persona construction.** See
[benchmarks.md](benchmarks.md).

## 6. Modelling priors - `data/processed/priors.json`

Not data. Household-size shape, age bands, education split, employment mix, asset-proxy bands,
food-insecurity and internet gradients, spending spread. Every block carries `_status`,
`_method` and, where it is tied to a published figure, `_calibrated_to`. See
[persona-construction.md](persona-construction.md).

---

## 7. HIECS 2021/22 microdata (pending) - column contract

Enforced by `spec.HIECS_2021_22`. `source_variable` is the name expected in the ERF export.

| Column | Type | Source variable | Rule |
|---|---|---|---|
| `hhid` | str | `hhid` | **dropped** at cleaning; never written to a processed file |
| `hhweight` | float | `hhweight` | >= 0; rows without it are dropped and counted |
| `governorate` | str | `gov` | mapped to our governorate keys |
| `urban` | int | `urbrur` | 0 or 1 |
| `hh_size` | int | `hhsize` | 1 to 30 |
| `total_exp_month` | float | `exp_tot` | >= 0, EGP 2021/22 |
| `food_exp_month` | float | `exp_food` | >= 0, EGP 2021/22 |
| `head_age` | int | `hh_age` | 15 to 110; 99 and 999 are missing codes |
| `head_female` | int | `hh_sex` | 0 or 1 |
| `head_education` | str | `hh_educ` | none / basic / secondary / tertiary |
| `head_employment` | str | `hh_empst` | optional |

Derived: `pc_exp_month = total_exp_month / hh_size`; `food_share = food_exp_month / total_exp_month`;
`stratum` from governorate and urban. Published checks on ingest: mean household size (4.02 +/- 0.15),
mean monthly expenditure (6517 +/- 400), national food share (0.393 +/- 0.03).

## 8. Arab Barometer microdata (pending) - column contract

Enforced by `spec.ARAB_BAROMETER`: `respid` (dropped), `wt`, `governorate`, `urban`, `age`,
`female`, `education`, `employment`, `ran_out_of_food`, `internet_use`; derived `age_band`;
published check on `ran_out_of_food` (0.68 +/- 0.04). Hold-out benchmark items must be removed
from any file used for persona construction before it is ingested for that purpose.
