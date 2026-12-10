# Persona construction and persona state (tasks M2-06, M2-07; blueprint 7.2, 7.3, 11.3)

Owner: M2. Code: [`personas.py`](../../services/population/personas.py),
[`attitudes.py`](../../services/population/attitudes.py),
[`persona_state.py`](../../services/population/persona_state.py).

## 1. What a persona is, and what it is not

A persona is a **synthetic household**, drawn by the sampler (see [sampling.md](sampling.md)) and
dressed with a synthetic name. It is not a real Egyptian, it is not an interview, and nothing it
"says" is survey evidence. Every output carrying persona text is labelled simulated.

- Synthetic ID (`A-001`) and a synthetic name from a fixed list. No source respondent identifier
  ever reaches a persona; with microdata, the positional `_id` from ingestion is kept separate and
  is not exposed (`source_record` is `None` under the current method).
- No sensitive attribute is ever inferred: religion, religiosity, sect, political affiliation,
  vote, ethnicity, tribe, health condition, disability, sexual orientation, immigration status and
  the rest of the list in `data/processed/priors.json` are simply not produced, and
  `assert_no_sensitive_attributes()` fails the build if one appears.

## 2. Four layers, kept apart

Every persona field carries `status` (where the number comes from), `layer` (how it reached the
persona), `confidence` and `missing`.

| Layer | Meaning | Examples |
|---|---|---|
| `observed` | copied from a published table | governorate, HIECS stratum |
| `derived` | computed by us from published numbers, method recorded | per-capita spending, quintile, today's prices |
| `modelled` | a modelling choice from `priors.json` | household size, age, education, attitudes |
| `generated` | wording a model wrote | the name, the dialect and tone note |

`generated` text may never be read as evidence. The Trust Agent (M2-12) checks that no claim in a
report rests on it.

Missing data is shown, not hidden: a persona states that we do not know its brand history,
because no source tells us.

## 3. Money and vintage

Both vintages are kept (blueprint 11.4): `hh_exp_2122` is the 2021/22 value, `hh_exp_now` is the
CPI-adjusted value, and the persona shows both. CPI is applied only to monetary fields. See
[cpi-vintage.md](cpi-vintage.md).

## 4. Survey-grounded attitudes

Thirteen attitude items that the Arab Barometer also measures. They exist so the system can be
checked against something real: they are the hold-out benchmark (see [benchmarks.md](benchmarks.md)).

For each item, `p = sigmoid(intercept + sum(beta_k * x_k))` over **centred** features
(`food_insecure`, expenditure quintile, urban, female, age, education, employed). Centring, binary
features included, makes the intercept the log-odds for an average Egyptian adult rather than for
an unusual one.

The intercept comes from one of two places:

- **anchored**: a published **2022** figure, carried forward with one term,
  `+ beta * ln(CPI_now / CPI_2021_22)` with `beta = 1`. A unit elasticity between the price level
  and the log-odds of reporting economic hardship, chosen a priori as the simplest defensible
  value, applied only to items tagged `economic_hardship`. Four items are anchored this way, which
  makes them a genuine forward prediction: 2022 evidence in, 2025 answers out, scored against the
  2025 publication the model never saw.
- **prior**: no anchor exists, so a structural prior is used and the reason is recorded with it.

**The tuning rule.** Coefficients and intercepts were set once, before any hold-out result was
computed, and are never adjusted to improve a benchmark score. A benchmark you tune against stops
being a benchmark. Calibration, when it happens, happens on a separate calibration set
(M2-15, M2-18), and the hold-out stays untouched.

## 5. Consumer state (blueprint 7.3)

`price_sensitivity`, `trust_propensity`, `convenience_preference`, `quality_priority`,
`category_familiarity`, `brand_familiarity`, `awareness`: bounded 0-1 scores built from persona
attributes with weights in `priors.json`, plus seeded noise. Each carries its formula in words.
These are **model variables, not measured traits**, and they say so.

Language and tone settings (dialect note, formality, register, literacy note) shape wording only.
They may never change a computed number (blueprint principle 8).

## 6. Memory and change rules

- **Stable facts are frozen.** A simulation may change what a persona thinks; it may not change
  who the persona is. Writing to a stable fact raises `ImmutableFactError`.
- **Every change records why.** `update(key, value, reason, round, source)` refuses an empty
  reason and stores the before value, the after value, the round and the source (the study, or the
  agent that influenced them).
- **A persona may only remember this simulation or its own evidence.** `remember()` accepts
  `origin="simulation"` or `origin="evidence"` and nothing else, so a persona can never claim to
  have lived through a real event. Memory is bounded to the 24 most recent study-relevant entries.
- **Replay.** `snapshot()` plus the change log rebuilds the end state exactly, which is what makes
  pause/resume/step/replay (M1-06) and reproducible runs possible.

## 7. What the consistency check asserts

`consistency_report()` is what the Trust Center shows for "persona consistency": no stable fact was
changed, no change lacks a reason, no state variable left its bounds, and no memory came from
outside the simulation or the evidence. It reports a pass rate, not a claim of correctness.

## 8. Known limitations

- Education, employment, household-size shape and the age distribution are modelled, not observed,
  until microdata access is granted; they are labelled `assumption` on every persona.
- Attitudes are predictions from a small model with seven features. Their benchmark errors are
  published in the Trust Center, including the items where the model is poor.
- The persona's social links are a modelled graph, not an observed network (M3 owns the dynamics).
- A persona's name, place label and dialect note are generated. They make the output readable;
  they are not evidence about anyone.
