# Limitations

Task M2-16. Blueprint 13, 23, 24. The short version of what this product cannot do, written so a
reader can find the ceiling before they find it the hard way.

## 1. The population is modelled, not sampled

We hold no respondent-level data. Agents are drawn from published marginal distributions with
modelled dependence between attributes, then the candidate sample closest to the published
marginals is kept. That means:

- **Joint structure is a model.** HIECS tells us the spending distribution and the Census tells us
  where people live; neither tells us which households are both poor and online. The engine says
  `calibrated_aggregate` on every run and the fallback is labelled wherever it reaches a user.
- **Governorate precision is not available.** HIECS publishes six strata, not twenty-seven
  governorates. Filtering to one governorate produces a warning saying so.
- **Weights are not ours.** Without microdata there are no survey weights, so weighted and
  unweighted counts are equal and the run says that too.

The microdata path exists and is tested; it switches on automatically once a licensed source is
approved and ingested ([sampling.md](sampling.md)).

## 2. Accuracy, as measured

On the Arab Barometer Wave IX hold-out, the simulated population is a mean 8.3 points away from
published national percentages, with 4 of 13 questions inside the survey's margin of error and a
worst error of 20 points ([benchmarks.md](benchmarks.md)). Eleven of the twenty-four hold-out
questions are not modelled at all, and the result says which and why.

No accuracy figure is promised for anything the benchmark does not cover — and the benchmark
covers national attitudes, not purchase behaviour.

## 3. Precision: the headline is a range below 400 agents

Eight independent draws of the same study give a standard deviation of 7.4, 5.5, 6.2 and 1.3
points at 50, 100, 200 and 400 agents. At 50 agents the same study returned 12% and 36%. Quoting
a point estimate from a small run is quoting noise ([calibration.md](calibration.md)).

## 4. Nothing has been checked against real people

No human study has been run. The product has been compared with published aggregates and with
itself, never with Egyptians answering our client's question
([human-validation.md](human-validation.md)).

## 5. Conversion is an assumption, not a forecast

Stated intent is multiplied by 0.3 to produce a modelled conversion rate. That number comes from
nothing in this repository; it is labelled `assumption`, it is editable per study, and actual
purchases are reported as missing, never estimated
([behavioural-assumptions.md](behavioural-assumptions.md)).

## 6. Known bias, open and closed

The model asserted gender gaps on eleven items with nothing published behind them; those are
removed. Two stereotyping findings in the simulation layer are open and owned by M3, and the
automated text check fails while they stand ([bias-audit.md](bias-audit.md)).

## 7. Licence ceiling

HIECS microdata is distributed for research. No legal review has been done for commercial use of a
study built on these sources, and the data-safety checklist records that as outstanding
([data-safety-checklist.md](../data-governance/data-safety-checklist.md)).

## 8. Language

Generated Arabic is checked automatically for Modern Standard markers, caricature phrases and
dialect labels tied to low education. It has not been reviewed line by line by an Egyptian
reader; the checklist for that review ships with the audit result and the review has not happened.

## 9. What a user may safely say

> These are simulated reactions from a synthetic Egyptian population built from published
> national statistics. On a hold-out of published survey questions the population is on average
> 8 points away from real Egyptians. Nobody real was interviewed. The ranking between scenarios
> held across every resampling test; the level of each number did not, below 400 agents.

And what they may not: that any number here is a forecast of sales, a measurement of a
governorate, or a finding about Egyptian women.
