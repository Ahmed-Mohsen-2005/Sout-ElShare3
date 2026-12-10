# Data governance

Where the data comes from, what we are allowed to do with it, and what must be true before a
restricted file is touched. Owned by M2.

| Document | What it covers |
| --- | --- |
| [data-access.md](data-access.md) | each source, how it is obtained, its access level and its approval state (M2-01) |
| [licences.md](licences.md) | licence and terms per source, and what each one forbids (M2-01) |
| [data-safety-checklist.md](data-safety-checklist.md) | the signed checklist: nine automated items and five manual ones (M2-19) |

The machine-readable version of all of this is [`data/registry.yaml`](../../data/registry.yaml),
which the engine reads at run time. A source that is not registered and approved cannot be used:
`services/population/registry.py` raises instead.

## Standing rules

- Restricted microdata never enters this repository. `data/raw/` is git-ignored and the check runs
  in CI (`python -m services.trust.data_safety`, item DS-01).
- No respondent identifier, and no pointer to a source record, reaches a persona or an export.
- Published figures are cited with their wave and page; derived figures say what they were derived
  from; assumptions say whose they are.
- HIECS microdata is licensed for research. Commercial use of a study built on it needs a legal
  review that has not happened (DS-13).

Methodology documents live in [../methodology/](../methodology/README.md).
