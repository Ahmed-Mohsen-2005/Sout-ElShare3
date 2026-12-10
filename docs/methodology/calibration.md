# Calibration procedure and sensitivity tests

Task M2-15. Blueprint 7.8, 17.3. Code: `services/trust/sensitivity.py`, tests in
`services/trust/tests/test_sensitivity.py`. Results in the Trust Center:
`GET /api/v1/trust/sensitivity`, and the `sensitivity` block of `GET /api/v1/trust/overview`.

## Part 1: what may be calibrated, and on what

The one rule that governs everything here: **nothing is ever fitted on the hold-out.** Arab
Barometer Wave IX (September 2025) exists to tell us how wrong we are. The moment a coefficient is
chosen by looking at it, it stops being able to do that, and no later result from it means
anything.

| Layer | May be calibrated? | On what | Status today |
| --- | --- | --- | --- |
| Sample selection | Yes | Published national marginals from the construction wave (HIECS 2021/22, Arab Barometer Wave VII 2021/22) | Active: candidate samples are scored against those marginals and the closest is kept, but only on targets the audience's own filters leave valid |
| Attitude model intercepts | Yes, before scoring | Published 2022 levels, carried forward by the CPI price-pressure term | Fixed before the hold-out was read; never refitted |
| Attitude model coefficients | Yes, before scoring | Published gradients and structural priors in `data/processed/priors.json` | Fixed; never refitted |
| Behavioural / price-response model | Yes, when data exists | Pilot or experimental data (M3-14) | Not calibrated: no experimental data exists |
| Anything at all | **No** | Arab Barometer Wave IX hold-out | Untouched, and the suite asserts it |

### The procedure, step by step

1. **Declare the split before building anything.** Construction sources and hold-out sources are
   separate entries in `data/registry.yaml` with `used_for` set. `services/trust/benchmarks.py`
   refuses to load a suite whose source is also marked as a construction source, so the split
   cannot quietly collapse.
2. **Fix the model.** Intercepts and coefficients are written into `data/processed/priors.json`
   with the reason for each value, and the model version (`attitudes-1`) is stamped on every
   result.
3. **Score once, change nothing.** `python -m services.trust.evaluation` produces the hold-out
   result. If the result is poor, the honest moves are to say so, to add evidence, or to change
   the model for a stated structural reason and re-version it — never to nudge a coefficient until
   the error falls.
4. **Run the sensitivity suite.** `python -m services.trust.sensitivity` measures how much of the
   result is real and how much is noise (part 2 below).
5. **Publish both.** The benchmark result and the sensitivity result are shown together in the
   Trust Center. A good benchmark number with an unstable sensitivity result is not a good result.
6. **When human data arrives (M2-18)**, it is split into calibration and test sets at collection
   time. Calibration happens on the calibration set only. The hold-out stays untouched.

### What was deliberately not done

The attitude model's worst item on the hold-out is off by about 20 points. Two coefficient changes
would have closed most of that gap. They were not made, because they would have been chosen by
looking at the answer. The error is reported in [benchmarks.md](benchmarks.md) instead.

## Part 2: sensitivity tests

A number that moves when nothing meaningful changed is not a finding. The suite re-runs the same
two-scenario study (10 EGP delivery fee against 5 EGP, same audience, same category) while varying
one thing that should not matter, and reports the spread of the headline — stated intent, in
percentage points — plus any change in which scenario is recommended.

**A recommendation flip is fatal.** Whatever the spread, if the recommended scenario changes
between two runs that differ only in the seed, the choice is inside the noise and must not be
presented as a decision. The tolerance for the level of the number is 5 points
(`sensitivity.TOLERANCE_PP`).

### Families

| Family | What varies | Why it should not matter |
| --- | --- | --- |
| resampling | population seed, simulation seed | A different draw of the same audience is the same audience |
| sample size | n in 50, 100, 200, 400 | The answer should be about the population, not about how many agents we ran |
| calibrated selection | 1 candidate sample against 50 | The answer must not be an artefact of picking the sample closest to the published marginals |
| prompt wording | advertised message and notes: absent, added, reworded | The same offer worded differently is the same offer |
| attitude shares | population seed, measured on the benchmark items | The modelled attitudes are reported to users in their own right |

### Results, rules engine, n = 200, 2024 seeds as listed in the code

| Family | Spread | Recommendation flips | Verdict |
| --- | --- | --- | --- |
| resampling | 9.0 pp | none | Unstable: the level of the headline is not reliable, though the ranking held across all six runs |
| sample size | 7.0 pp | none | Unstable in level, stable in ranking |
| calibrated selection | 0.0 pp | none | Stable: the result is not an artefact of sample selection |
| prompt wording | not run | - | Not measurable on the rules engine; free text never enters the rules model |
| attitude shares | 10.5 pp (worst item) | n/a | Unstable at item level: see below |

### The precision of the headline at each sample size

Eight independent draws per size, same brief, same simulation seed. `sd before WOM` is the same
spread measured on the first reaction, before the word-of-mouth rounds.

| n | mean | min | max | sd | sd before WOM |
| --- | --- | --- | --- | --- | --- |
| 50 | 21.5% | 12% | 36% | 7.4 pp | 7.2 pp |
| 100 | 20.0% | 12% | 28% | 5.5 pp | 4.9 pp |
| 200 | 22.0% | 12% | 30% | 6.2 pp | 4.4 pp |
| 400 | 20.0% | 18% | 22% | 1.3 pp | 2.7 pp |

Two findings, both of which change how the product should be used:

1. **Below about 400 agents the headline is not a number, it is a range.** At n = 50 the same
   study returned 12% and 36% on different draws. Anyone quoting a point estimate from a 50-agent
   run is quoting noise. The UI should not offer small sample sizes without this spread beside
   them.
2. **The word-of-mouth rounds amplify sampling noise at small n and damp it at large n.** The
   first-reaction spread falls roughly as the square root of n (7.2, 4.9, 4.4, 2.7), which is what
   independent sampling predicts. The final spread does not: it is *larger* than the
   first-reaction spread at n = 100 and 200, and much smaller at n = 400. With three ties per
   agent, a small population lets one cascade run through a large share of the network; a larger
   population averages the cascades out. This is a property of the social model, not a bug in it,
   and it is a reason to treat small-n social effects with suspicion.

### Attitude shares

The modelled attitude shares are tested separately because the study headline cannot see them: the
simulation reads a persona's circumstances, not its modelled attitudes. Across four draws of 200
agents the worst-moving benchmark item moved 10.5 points (`children_life_better` 53.5% to 64.0%,
`dissatisfied_education_system` 44.0% to 54.5%). **An item-level attitude share from a 200-agent
run is not a reportable number**; the benchmark runs at 400 agents with three repeats for this
reason, and the confidence rubric already lowers confidence on small samples.

### What the suite does not test

- **Prompt wording on the LLM engine.** It is implemented and runs under `SES_ENGINE=llm`
  (`python -m services.trust.sensitivity --engine llm`), but the result in this document is from
  the rules engine, so the row says "not run" rather than showing a zero. A zero we did not
  measure would be worse than a blank.
- **Robustness to a different population model.** The suite varies draws from one model, not the
  model itself. Replacing the calibrated-aggregate fallback with licensed microdata (M2-02) is the
  test that matters there, and it is not a sensitivity test but a different measurement.
- **Whether the answer is right.** That is the hold-out benchmark's job
  ([benchmarks.md](benchmarks.md)). A perfectly stable model can be stably wrong.

## Re-running

```
python -m services.trust.sensitivity                 # rules engine, stores the result
python -m services.trust.sensitivity --engine llm    # includes the prompt-wording family
```

Results are stored in the `sensitivity_results` table of the run database and read back by
`GET /api/v1/trust/sensitivity`. The Trust Center overview shows the stored result and does not
run the suite itself, so the overview stays fast.
