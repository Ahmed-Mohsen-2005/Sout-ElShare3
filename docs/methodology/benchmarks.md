# Benchmark hold-out and evaluation results (tasks M2-09, M2-10; blueprint 7.8, 17.3)

Owner: M2. Suite: [`data/processed/benchmarks/ab9_egypt_holdout.json`](../../data/processed/benchmarks/ab9_egypt_holdout.json).
Code: [`services/trust/benchmarks.py`](../../services/trust/benchmarks.py),
[`evaluation.py`](../../services/trust/evaluation.py), [`metrics.py`](../../services/trust/metrics.py).

## 1. The suite

24 questions from the **Arab Barometer Wave IX Egypt Public Opinion Report** (fieldwork 11-25
September 2025, n = 1,225, margin of error ±3 points). Each entry stores the question, the
response category, the published national percentage, the page it was read from, and whether the
figure is printed exactly, as an approximation ("roughly 60 percent"), or as the sum of two
printed categories (for example bad + very bad).

**13 are scorable**: the consumer model produces an answer for them. **11 are not**, and they stay
in the suite with the reason: a multi-category economic item, a municipal service, or a political
attitude with no consumer-behaviour analogue. Reporting "we cannot answer 11 of 24" is the honest
number; dropping them would make the suite look better than it is.

## 2. The split, and why it is real

| Set | Contents |
|---|---|
| **Construction** | Wave VII (2022) items: ran out of food, women's main activity. Wave IX media and internet items. The four 2022 comparison figures the attitude model anchors on. |
| **Hold-out** | Every Wave IX **2025 attitude** item in the suite. |

The split is by item and wave, so the model predicts 2025 answers using only 2022 evidence and
structure. It is enforced in three places: `data/registry.yaml` marks the Wave IX source
`used_for: [benchmark_holdout]` and nothing else; `benchmarks.load()` refuses a suite whose source
is also used for construction; and a test asserts that no hold-out question key and no 2025
attitude value sits in the construction data file. The two 2025 attitude values that used to sit
in `arab_barometer.json` were removed when the suite was built.

**The tuning rule.** Coefficients and intercepts were fixed before any hold-out number was
computed and have never been adjusted to improve a score. A benchmark you tune against measures
nothing. Calibration happens on a separate set (M2-15, M2-18); the hold-out stays untouched, and
the Trust Center states that explicitly.

## 3. How a question is scored

The benchmark holds **published national percentages**, not respondent-level data, so the
comparison is aggregate against aggregate: the share of simulated agents answering yes against the
published share. That supports:

- absolute and signed error on the share;
- a tolerance test at the survey's own margin of error (±3 points, ±6 for an approximate figure);
- subgroup error and the gap between subgroups, where the report prints a subgroup figure;
- repeat-run stability across independently drawn populations;
- response-diversity and collapse checks on the simulated panel.

It does **not** support a Brier score or a log loss against real outcomes, because there are no
real per-person outcomes to score against. `choose_metrics()` refuses to offer them, and the
limitation is printed with the result instead of a familiar metric computed on the wrong data
(blueprint 7.8: "Do not calculate a metric merely because it is familiar").

## 4. Results

Run: 600 agents, 3 repeat populations, attitude model `attitudes-2`, benchmark
`ab9_egypt_holdout_v1`. Reproduce with `python -m services.trust.evaluation`.

| Question | Observed | Predicted | Error | Inside ±3pp | Intercept |
|---|---|---|---|---|---|
| gap between rich and poor is a great problem | 49% | 69% | 20.3 pts | no | prior |
| satisfied with electricity provision | 87% | 68% | 19.3 pts | no | prior |
| uninterested in politics | 76% | 90% | 14.5 pts | no | anchored |
| economy is the most important challenge | 60% | 72% | 11.7 pts | no | anchored |
| children's quality of life will be better | 69% | 58% | 10.7 pts | no | prior |
| has thought about emigrating | 22% | 30% | 7.8 pts | no | anchored |
| dissatisfied with healthcare | 58% | 51% | 7.0 pts | no | prior |
| dissatisfied with housing | 68% | 75% | 6.7 pts | no | prior |
| government doing badly at keeping prices down | 85% | 89% | 3.7 pts | no | prior |
| could not afford enough food in 30 days | 60% | 62% | 2.0 pts | **yes** | prior |
| economic situation is bad or very bad | 72% | 74% | 1.8 pts | **yes** | anchored |
| economy will improve in the next few years | 47% | 46% | 1.5 pts | **yes** | prior |
| dissatisfied with the education system | 58% | 57% | 0.5 pts | **yes** | prior |

**Mean absolute error 8.3 points. RMSE 10.5 points. Bias +2.3 points (the model leans
pessimistic). 4 of 13 questions land inside the survey's own margin of error.** By intercept kind:
anchored items 9.0 points over 4 questions, prior items 8.0 points over 9.

Repeat-run stability: the worst question moves by 5.2 points in range (SD 2.2 points) across three
independently drawn populations, so the large errors above are model error, not sampling noise.

### Model version note: attitudes-1 to attitudes-2

The first scored run used `attitudes-1`, which carried a gender coefficient on eleven of the
thirteen items with no published gendered figure behind any of them. The bias audit
([bias-audit.md](bias-audit.md), finding B-01) removed every unsupported gender coefficient and
kept the one that a construction-wave figure supports. That change was made because the model was
asserting a difference it could not source, **not** to improve this benchmark, and it barely moved
it: mean absolute error went from 8.2 to 8.3 points, bias from +2.4 to +2.3, and the same four
questions land inside the margin of error. The only visible change is in the subgroup rows below.

### Subgroups

| Subgroup | Observed | Predicted | Error |
|---|---|---|---|
| economy as top challenge, women | 67% | 75% | 8.4 pts |
| economy as top challenge, men | 54% | 68% | 14.1 pts |
| could not afford food, tertiary-educated | 38% | 42% | 4.1 pts |

The hold-out shows a real 13-point gender gap on the top-challenge item. Since `attitudes-2` the
model has no gender term on that item, so it predicts almost no gap and is 14 points out on men.
This is left as it is. Adding a gender coefficient now would be fitting on the hold-out, which
would destroy the only out-of-sample measurement we have; the gradient should be estimated from
licensed respondent-level data (M2-02), not guessed from the answer sheet. Recorded as bias-audit
finding B-07.

## 5. Where the model is poor, and why

- **"A great problem"-style intensity questions.** The model has no way to distinguish "a problem"
  from "a great problem", and it over-predicts the strongest category by 20 points. This is the
  single clearest thing to fix: ordered categories need an ordered model, not a binary one.
- **Services the persona knows nothing about.** Electricity satisfaction is off by 19 points,
  because no persona attribute speaks to utility provision. The prior was simply wrong, and no
  feature in the model could have corrected it.
- **Political engagement.** The 2022 anchor for political disinterest was 90% and the model keeps
  it there; the real figure fell to 76%. Price pressure does not move this item, and nothing else
  in the model does either.
- **Generational optimism.** Under-predicted by 10 points: the model treats optimism as a
  reflection of present hardship, and Egyptians evidently do not.

What went right is worth naming too: the one item with both a published 2022 anchor and a clear
economic mechanism, the evaluation of the economy, came out 2 points from the published 2025
figure using only 2022 evidence and a unit-elasticity price term. That is the mechanism working.

## 6. What this does and does not license

It licenses saying: on a hold-out of published survey questions, the simulated population is on
average 8 points away from real Egyptians, with the errors above, and it is honest about the
eleven questions it cannot answer at all.

It does not license calling the platform accurate, quoting a single headline accuracy figure, or
letting any result carry a "higher evidence" label. The confidence rubric
([confidence.md](confidence.md)) caps every label at **moderate** while this is the benchmark
result and the sampler is the aggregate fallback.

## 7. Next

1. Ordered-category model for intensity questions (the largest single error source).
2. Arab Barometer microdata, so subgroup validation rests on more than three printed figures and
   the coefficients can be fitted on a calibration split (M2-02, M2-15).
3. Human validation against recruited respondents on the consumer questions the survey never asks
   (M2-18): the benchmark above tests attitudes, not purchase behaviour, and purchase behaviour is
   what the product actually sells.
