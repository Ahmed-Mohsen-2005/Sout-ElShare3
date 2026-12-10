# Sampling methodology (tasks M2-04, M2-05; blueprint 7.2, 8.5, 17.1)

Owner: M2. Code: [`services/population/sampling.py`](../../services/population/sampling.py).

## 1. Two methods, always named

Every run reports which method produced its sample. The product never shows a number without
saying which of these it rests on.

### `microdata` (not available yet)

Whole respondent or household records are drawn from a licensed survey file with probability
proportional to the survey weight. Because a whole record is kept together, the joint distribution
of attributes is the survey's, not ours. This becomes available the moment a restricted source in
`data/registry.yaml` reaches `approval_status: approved` and
`python -m services.population.ingestion.pipeline <dataset>` has run. No code change is needed:
`available_method()` switches on its own.

### `calibrated_aggregate` (what runs today, labelled a fallback)

We have published marginals, not microdata. The sampler therefore:

1. draws a governorate with probability proportional to its Census 2017 population (national
   audiences) or uses the one the user chose;
2. draws urban/rural with that governorate's census urban share;
3. draws household size from the prior shape in `data/processed/priors.json`, whose blend is set
   so the national mean sits on the published HIECS mean of 4.02;
4. draws per-capita monthly expenditure from a lognormal centred on the published HIECS mean for
   that stratum, with sigma 0.46 within a stratum (the national 0.506 implied by the published
   mean/median, less the part of the spread that is between strata);
5. assigns the expenditure quintile from the national lognormal;
6. draws age, then education conditional on urban/rural, age and quintile, then occupation
   conditional on gender, age, urban/rural and education;
7. draws food insecurity and internet use from gradients whose weighted means are held on the
   published Arab Barometer figures;
8. **rejects** any record that is not a plausible household (see §3) or that the audience filters
   exclude, and draws again.

Then **calibrated sample selection**: 25 candidate samples are drawn and the one closest to the
published targets is kept. With 50 agents, sampling noise alone can move a marginal by several
points, and a user comparing two scenarios should not be reading that noise. The selection is part
of the method and is reported in `selection.candidate_samples`.

**What this method cannot do, stated plainly:** the dependence between attributes is our model,
not an observation; no survey weights exist for us to apply, so weighted and unweighted counts are
equal; and nothing here supports a claim of representativeness beyond the published marginals the
sample was calibrated to.

## 2. Calibration is never applied to a filtered audience

A target that the audience's own filters condition on is dropped, not applied. A sample of the
poorest two quintiles in rural Egypt is *supposed* to sit below the national mean expenditure;
scoring it against that mean would push it back toward the national average and manufacture
evidence. `applicable_targets()` decides this:

| Target | Dropped when the audience filters on |
|---|---|
| mean household size | governorate, area, household size, children, income/asset band, internet |
| mean per-capita spending | the same list |
| ran out of food | governorate, area, income/asset band, age, education, employment, internet |
| uses internet | the same list, plus the internet filter itself |
| women who are housewives | governorate, area, income/asset band, age, education, employment |

When nothing applicable is left, one sample is drawn and `calibrated_on` is empty. The Population
Explorer shows every target row with an `applies` flag, so a greyed-out row means "shown for
context, not used to judge this sample".

## 3. Plausibility rules (blueprint 7.2)

A drawn record is rejected unless: household size is 1 to 20; children do not exceed household
size minus one; the respondent is at least 20 (the simulated respondent is the household's
purchase decision-maker, not a random individual); a tertiary-educated respondent is at least 21;
a retired respondent is at least 55; per-capita expenditure is positive.

## 4. Audience filters (M2-05)

Supported: governorate, urban/rural, age band, education level, employment status, expenditure
quintile, purchasing-power band, household size range, has children, internet use. A filter the
source cannot support is **recorded in `unsupported` and reported as an error**, never silently
ignored.

Education, employment status and the purchasing-power band are **modelled**, not survey variables,
until microdata access is granted. Filtering on any of them raises a `modelled_*` warning that the
UI shows next to the result.

## 5. Coverage warnings

| Code | Level | Raised when |
|---|---|---|
| `unsupported_filter` | error | the caller asked for a filter the data cannot support |
| `thin_frame` | error | fewer than 30 source records match (microdata method) |
| `rare_audience` | warning | the audience is under 2% of the modelled population |
| `many_filters` | warning | four or more filters are active |
| `modelled_education` / `modelled_employment` / `modelled_asset_proxy` | warning | a modelled attribute is filtered on |
| `governorate_precision` | info | a single governorate is chosen: HIECS publishes six strata, not 27 governorates, so the figure is a stratum estimate shown for that governorate |

An audience so narrow that the engine cannot fill the sample fails loudly ("this audience is too
narrow for the population evidence we have") rather than returning a thin sample quietly.

## 6. Reproducibility

The same `AudienceDefinition` and seed produce the same records. The seed, the method, the
candidate-sample count and the audience definition are all stored with the run, so a run can be
replayed exactly (blueprint principle 5).
