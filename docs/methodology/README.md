# Methodology

How every number in Sout El Share3 is produced, and what each one is worth. Owned by M2
(`services/population/`, `services/trust/`, `data/`).

| Document | What it covers |
| --- | --- |
| [sampling.md](sampling.md) | how agents are drawn, the two sampling methods, coverage warnings (M2-04, M2-05) |
| [persona-construction.md](persona-construction.md) | how a drawn record becomes a persona with facts, attitudes, state and memory (M2-06, M2-07) |
| [data-dictionary.md](data-dictionary.md) | every field in `data/processed/`, its source and its status (M2-03) |
| [cpi-vintage.md](cpi-vintage.md) | 2021/22 money and today's money, and why adjusting prices does not update behaviour (M2-14) |
| [behavioural-assumptions.md](behavioural-assumptions.md) | every assumption between a persona's circumstances and a business number (M2-16) |
| [benchmarks.md](benchmarks.md) | the hold-out benchmark, the results, and where the model is poor (M2-09, M2-10) |
| [calibration.md](calibration.md) | what may be calibrated on what, and the sensitivity suite (M2-15) |
| [confidence.md](confidence.md) | the confidence rubric and its ceilings (M2-11) |
| [bias-audit.md](bias-audit.md) | stereotyping checks, the Egyptian Arabic review, and the findings register (M2-17) |
| [human-validation.md](human-validation.md) | the human validation loop, its splits and its locks (M2-18) |
| [limitations.md](limitations.md) | the short version of what this product cannot do |

Governance documents live in [../data-governance/](../data-governance/README.md).

## The rules these documents exist to keep

1. Every number carries provenance: `published`, `derived` or `assumption`, with its source.
2. Models and data produce numbers; the LLM writes language and may never change a computed value.
3. Interest, stated intent, modelled conversion and actual purchases are different measures and
   stay apart.
4. Nothing is ever fitted on the hold-out.
5. Missing data and low confidence are shown, never filled in.
6. Every output is labelled simulated. No persona is a real interviewed Egyptian.
