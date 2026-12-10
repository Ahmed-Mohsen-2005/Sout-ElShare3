# services/analytics (owner: M3)

Deterministic analysis of simulated reactions. Everything here is computed from the behaviour model's
structured outputs; no LLM changes a number. All outputs are **simulated** and uncalibrated until real
experiments exist (task M3-14).

| Module | What it does |
|---|---|
| `analysis.py` | `summarize()` for one scenario (legacy keys kept), `measures()` (interest / stated intent / modelled conversion / actual purchases kept separate), `confidence()`, `recommend()` |
| `stats.py` | Seeded helpers: quantiles, percentile bootstrap, exact-binomial share interval, paired difference |
| `segments.py` | Segment table with 95% intervals, `MIN_N` support flag, governorate precision warning, largest supported gaps |
| `pricing.py` | Acceptance curve with bootstrap bands, logistic fit (price at 50% acceptance), arc elasticity, revenue proxy with interval, WTP quantiles and histogram, `price_sweep()` (full re-simulation at several prices) |
| `clustering.py` | Objection and motivation themes: TF-IDF char n-grams (or sentence-transformers with `SES_EMBEDDINGS=sentence-transformers`), spherical K-means, k by silhouette |
| `sensitivity.py` | One-at-a-time +/-25% perturbation of behavioural coefficients on first-reaction stated intent |
| `results.py` | `analysis_results()` and `comparison_results()`: every value as a shared-schema `AnalysisResult` row with interval and method |

## Intervals
* Shares (segments, themes, interest, headline): the bootstrap over agents resamples a Binomial(n, p), so the
  percentile interval is computed exactly from that distribution (`stats.share_interval`): no Monte Carlo noise.
* Price curve, revenue-maximising price and median WTP: percentile bootstrap, seeded.
* Scenario differences: paired bootstrap over the same agents (common random numbers).

## Honesty rules applied
* Segments below `MIN_N = 10` agents are shown but marked unsupported; governorate rows always carry a warning
  that spending is grounded at HIECS region level.
* Brand preference needs a reference price for the current option; without one it is `missing`, not 0.
* `actual_purchases` is always `null` with status `missing` until real sales data is loaded.
* Modelled conversion carries status `assumption` (an assumed intent-to-purchase rate).

## Summary keys added by M3-07 (additive; old clients keep working)
`interest_ci`, `segment_gaps`, `pricing`, `brand_preference`, `themes`, `sensitivity`; segment rows gain
`ci`, `interest_pct`, `median_wtp`, `top_objection`, `supported`, `warnings`; price curve points gain `lower`/`upper`.
`summarize(..., deep=False)` skips themes and sensitivity for repeat runs that only need the headline.

## Business calculations (M3-08, `business.py`)
`business_case(summary, brief, assumptions)` and `rank_scenarios([(summary, brief), ...], assumptions)`.
Formulas are listed in the module docstring and unit-tested against hand calculations. Every assumption is
returned with its source (`user`, `scenario`, `default`, `missing`). Without a reachable audience, volumes are
per 1,000 people reached; without unit or fixed costs, margin, break-even and profit are `missing`. Low/base/high
cases use the stated-intent 95% bounds and an assumed conversion range. The readiness checklist's best verdict is
"ready for a real-world test (not for launch)". Outputs carry status `assumption` and say they are not a market forecast.
`run_scenarios(..., assumptions=...)` returns `business` next to `comparison`.

## Decision Evidence Graph (M3-09, `evidence.py`)
`evidence_graph(run_id, people, run_scenarios_result, context)` returns an `EvidenceGraph`-shaped dict covering
every evidence kind of blueprint 5.4 (question, scenarios, population, data sources, model versions, segments,
simulated personas and reactions, social changes, model outputs, stability, validation, assumptions) and
structured `recommendations`, each with its own `recommendation` node and `supports` / `contradicts` / `uses` /
`tested_in` edges. Recommendation text is generated from the same numbers that sit on its linked nodes (tested).
Validation nodes stay `missing` until real data exists. `why(graph, recommendation_id)` returns the sub-graph
for the "Why this recommendation?" view. `recommend()` in `analysis.py` keeps the legacy plain strings.

## Calibration to real experiments (M3-14, `calibration.py`)
Pilot rows `{price, offered, bought, split, source, method}` from a real experiment (M2-18). `fit_logistic` is a
binomial maximum-likelihood fit with standard errors and delta-method intervals; `conversion_ratio` estimates
the intent-to-purchase rate that replaces the assumed `DEFAULT_CONVERSION`; `calibrate` fits on train+validation
rows and reports error on test rows only (test rows never enter a fit). With no pilot data every output says
`uncalibrated`. When a brief carries `pilot_data`, `pricing.price_response` adds `calibration` and a
`calibrated_curve`; agent-level WTP stays labelled uncalibrated. Tests use synthetic draws from a known curve,
never presented as pilot data.
