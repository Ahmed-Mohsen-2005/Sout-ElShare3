# Data access: applications, status and terms (task M2-02)

Owner: M2. Blueprint 7.2, 11.1, 20 Phase 0, 27 Q3-Q4.

This file is the record of how each dataset was obtained, what we are allowed to do with it, and
what is still outstanding. The machine-readable version of the same facts is
[`data/registry.yaml`](../../data/registry.yaml); if the two disagree, the registry is wrong and
must be corrected, because the API serves the registry.

## 1. Status board

| Source | What we need it for | Access route | Status | Blocker |
|---|---|---|---|---|
| HIECS 2021/22 **published aggregates** | stratum means, household size, food share | UNU-WIDER EGYMOD country report (public PDF) | **in use** | - |
| HIECS 2021/22 **microdata** (ERF harmonized) | joint distributions, real survey weights, education and employment variables | ERF Open Access Micro Data Initiative, account + project application | **applied for, not granted** | ERF review; non-commercial licence (see §4) |
| Arab Barometer Wave VII Egypt **report** | food insecurity, women's employment, internet use | public PDF | **in use** (persona construction) | - |
| Arab Barometer Wave IX Egypt **report** | benchmark hold-out questions | public PDF | **in use** (benchmarks only) | - |
| Arab Barometer **microdata** (Waves VII, IX) | subgroup distributions for the benchmark, attitude variables | free registration and download | **requested, not downloaded** | registration pending |
| CAPMAS Census 2017 | governorate population and urban share | public compilation | **in use** | figures re-read from a secondary compilation; re-check against the CAPMAS release before a commercial launch |
| CAPMAS / CBE CPI | inflation adjustment of 2021/22 money values | public releases | **in use** | latest fiscal-year index is an estimate |

Update this table and `data/registry.yaml` in the same commit. Nothing else in the product is
allowed to claim access we do not have: `/api/v1/population/coverage` reports
`microdata_available: false` until a restricted source reaches `approval_status: approved`.

## 2. What happens while microdata access is pending

The population engine runs on **published aggregates** with a calibrated sampler, which is
labelled as a fallback everywhere it is used (see [sampling.md](../methodology/sampling.md)).
Concretely:

- joint distributions of household attributes are **modelled**, not observed, so the sampler
  cannot claim to preserve the survey's real joint structure;
- survey weights are not available to us, so weighted and unweighted counts are equal in the
  current fallback and the Population Explorer says so;
- education and employment are modelled from priors in `data/processed/priors.json`, labelled
  `assumption` on every persona.

The ingestion pipeline (`services/population/ingestion/`) is written and tested against the
column contract in `spec.py`, so the day a licensed export arrives the only work left is placing
the file in `data/raw/<dataset>/` and running:

```
python -m services.population.ingestion.pipeline hiecs_2021_22
```

## 3. Handling the files when access is granted

1. Download through the authorised account only. Never through a mirror or a re-upload.
2. Put the original, unmodified file in `data/raw/<dataset>/`. That directory is gitignored
   (`.gitignore`) and must never be committed, pasted into an issue, or attached to a PR.
3. Record in `data/registry.yaml`: `access_date`, the exact `licence` and `terms` text, the
   `checksum` of the raw file, the `weight_variables`, and the codebook's variable list.
4. Flip `approval_status` to `approved` only once a named person has read the licence.
5. Run the pipeline. It drops source identifiers, normalises weights, records missingness, and
   validates against the published tables before writing anything to `data/processed/microdata/`.
6. Fill in [`../methodology/data-dictionary.md`](../methodology/data-dictionary.md) from the
   codebook, variable by variable.
7. Re-run the benchmark evaluation (`python -m services.trust.evaluation`) and record in the
   Trust Center that the figures now rest on microdata rather than on priors.

## 4. Licence terms that constrain the product

- **ERF HIECS 2021/22 is non-commercial research use only.** It may be used for the hackathon and
  for research, and it may **not** be used in a paid product without a separate agreement with ERF
  and CAPMAS. This is a business blocker, not a detail: see task B-09 and
  [`licences.md`](licences.md). Until it is resolved, any commercial version of Sout El Share3
  must run on the published aggregates or on data we have separately licensed.
- **Arab Barometer** requires attribution and forbids redistribution of respondent-level data.
  Citing published percentages in the product, as the Trust Center does, is permitted.
- **CAPMAS Census and CPI** are public official statistics; attribution is required.

## 5. What we will not do

- No scraping of a dataset we have not been granted.
- No respondent identifiers in any processed file, persona, log, export or prompt.
- No attempt to re-identify a respondent, and no joining of microdata with any other file that
  could make re-identification possible.
- No claim in the UI, the report or the pitch that the platform uses microdata before the
  registry says it does.
