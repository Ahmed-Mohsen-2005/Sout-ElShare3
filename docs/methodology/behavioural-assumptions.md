# Behavioural assumptions

Task M2-16. Blueprint 13, 20 Phase 0. This document lists every assumption that stands between a
persona's circumstances and a number a user reads, says who owns the code, and says what would
replace the assumption with evidence.

Nothing here is a measurement unless the table says so. Owners follow `CLAUDE.md`: M2 owns
`services/population/` and `services/trust/`, M3 owns `services/simulation/` and
`services/analytics/`. Where this document reports an assumption in another member's folder, it is
reporting it, not defending it.

## 1. From circumstances to attitudes (M2, `services/population/attitudes.py`)

| Assumption | Value | Status | What would replace it |
| --- | --- | --- | --- |
| Attitudes are a logistic function of centred persona features | - | assumption | respondent-level Arab Barometer data (M2-02), fitted rather than specified |
| Anchored items carry the published 2022 level forward | logit of the 2022 figure | derived from published | a newer published figure, or microdata |
| Price pressure shifts hardship items with unit elasticity | β = 1.0 on ln(CPI now / CPI 2021/22) | assumption | an estimated elasticity from two or more waves |
| Items with no anchor use a structural prior | per item, with a written reason | assumption | a published figure for that item |
| Gender gradients | zero everywhere except the food item | mixed: the food gradient is published (women 71%, men 65%), the rest were removed | microdata; see [bias-audit.md](bias-audit.md) B-01 |
| Region, age, education and class gradients | per item | assumption | microdata; subgroup gaps built on them are marked not reportable (B-02) |

## 2. From attitudes to a reaction (M3, `services/simulation/simulate.py`)

The rules engine is a utility model: `utility = fit − pain + noise`, intent is
`round(3 + 1.1 × utility)` clipped to 1–5, and a decision is `interested` at intent ≥ 4.

| Assumption | Value | Status | Note |
| --- | --- | --- | --- |
| Price sensitivity rises with hardship | 0.6 + 0.8·food-insecure + 0.4·(quintile ≤ 2) − 0.3·(quintile 5) | assumption | shape is plausible, the coefficients are chosen |
| Category fit | per category, from household size, age, children, employment, connectivity | assumption | none of these weights is estimated |
| Channel fit | online/delivery +0.35 urban, −0.55 rural; no internet makes an online offer nearly impossible | assumption, except the internet rule | the internet rule follows from a persona fact rather than a weight |
| Budget burden | monthly cost ÷ category budget, capped at 4; one-time purchases judged against three months of household spending | assumption | the three-month rule is a stand-in for savings and instalments |
| Reaction noise | Gaussian, SD 0.45 on the utility | assumption | this is why repeat runs differ; see [calibration.md](calibration.md) |
| Willingness to pay | the price at which utility falls below the intent-4 threshold, found by bisection | derived from the above | inherits every assumption above it |
| Objection by age | `trust_quality` for every agent aged 50+, `price_too_high` otherwise | assumption, **flagged** | bias audit B-06, owner M3 |
| Time-saving reason reachable only by employed women | - | assumption, **flagged** | bias audit B-05, owner M3 |

## 3. Word of mouth (M3, `services/simulation/simulate.py`)

| Assumption | Value | Status |
| --- | --- | --- |
| Social graph | three ties per agent, weighted toward same governorate, same area, similar age and similar quintile | assumption |
| Influence weight | 0.6 for agents under 40, 0.45 otherwise | assumption |
| Herding control | Friedkin–Johnsen anchoring to the agent's own first reaction, λ = 0.4, at most one intent point of movement per round | assumption, and a deliberate brake |
| Sharing probability | 0.75 for daily internet users, 0.4 otherwise | assumption |
| Rounds | 2 by default | assumption |

The herding control exists because an unconstrained social round collapses a simulated population
onto one opinion. It is a brake on a known failure mode, not a measured social process. The
sensitivity suite shows the social rounds amplifying sampling noise below about 400 agents
([calibration.md](calibration.md)).

## 4. From a reaction to a business number (M3, `services/analytics/analysis.py`)

| Assumption | Value | Status |
| --- | --- | --- |
| Interest | intent ≥ 3 | definition |
| Stated intent | intent ≥ 4 | definition |
| Modelled conversion | stated intent × 0.3 | **assumption**, editable per study |
| Actual purchases | never produced | missing, and shown as missing |

The intent-to-purchase rate is the single most load-bearing assumption in the product: it converts
a simulated opinion into something that looks like a forecast. It is labelled `assumption`
everywhere it appears, it is editable per study, and no run has ever been compared with real
sales. Blueprint principle 3 is why these four measures are kept apart and never summed into one
headline.

## 5. Money (M2, `services/population/cpi.py`)

Covered in full in [cpi-vintage.md](cpi-vintage.md). The assumption that matters: adjusting a
2021/22 budget by the price index says what that basket costs today, not that the household still
buys it. Substitution, smaller packs and going without are not modelled.

## 6. What none of this models

- Habit, loyalty and brand history: no source tells us a household's brand history, and the
  persona carries the gap as a missing fact rather than a guess.
- Supply, distribution and competitor response.
- Seasonality, Ramadan, school terms and harvest cycles.
- Anything that happened after the data was collected, except the price level.
