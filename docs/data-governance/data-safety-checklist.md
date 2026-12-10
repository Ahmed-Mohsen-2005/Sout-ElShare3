# Data-safety checklist

Task M2-19. Blueprint 11.3, 16.2, 25. Automated checks: `services/trust/data_safety.py`
(`python -m services.trust.data_safety`), tests in `services/trust/tests/test_data_safety.py`,
live at `GET /api/v1/trust/data-safety`.

The checklist is a document a person signs. The items a machine can verify are verified by the
machine, against this repository as it stands, so the signature is over a checked state rather
than an intention. The items a machine cannot verify are listed below it, with an owner, and they
are outstanding.

## Automated items

Run `python -m services.trust.data_safety`. All nine pass on the current repository.

Each check reports `pass`, `fail` or `not_run`. DS-01 and the licence-document half of DS-09 read the git repository (`git ls-files`, `.gitignore`, `docs/`), which a deployed server or container does not have. There they report `not_run` with the reason, never `fail` and never `pass`, and `automated_passed` stays false. CI runs every check on the repository for each pull request, and a test fails if any check is `not_run` there. The registry half of DS-09 runs everywhere.

| id | What it asserts | How it is checked |
| --- | --- | --- |
| DS-01 | restricted microdata is never committed, and `data/raw/` is git-ignored | `git ls-files data/raw` returns nothing, and `.gitignore` contains the path |
| DS-02 | every restricted source records its licence, terms and approval status | every non-public entry in `data/registry.yaml` has all three |
| DS-03 | a source that is not approved cannot be used by the engine | the gate is called on every pending source and must raise for each |
| DS-04 | no respondent identifier or pointer to a source record reaches a persona; agent ids are synthetic | every persona key is matched against identifier patterns, and every id against `A-\d+` |
| DS-05 | no processed file carries a source identifier column | the keys of every processed file are matched against the same patterns |
| DS-06 | every persona that leaves the service is labelled simulated | the preview payload is built and its labels read |
| DS-07 | the engine never infers or stores a sensitive attribute | persona keys are checked against `attitudes.SENSITIVE` |
| DS-08 | every data file matches its recorded checksum | `registry.verify_checksums()` |
| DS-09 | research-only sources are listed and commercial use is not implied | registry terms plus the presence of the licence document |

### What DS-04 fixed

The persona previously carried `source_record`, the positional row id the ingestion pipeline
assigns. That id is synthetic, but it is an index into a licensed microdata file: anyone holding
the same file could have linked a persona back to a household. Personas now carry only
`from_microdata`, a boolean. The frame-level counts stay in the run metadata, where they belong.

## Manual items, outstanding

| id | What a person must confirm | Owner | Status | Blocks |
| --- | --- | --- | --- | --- |
| DS-10 | the ERF/CAPMAS microdata agreement is signed and the named user holds the file | M2 | not started | the microdata sampling path (M2-02) |
| DS-11 | restricted files live on an access-controlled machine, not in this repository or a shared drive | M2 | no restricted file held yet | - |
| DS-12 | a re-identification review of any output built from microdata, before a client sees it | M2 | not applicable until microdata is ingested | - |
| DS-13 | legal review of licence terms before any commercial use of a study built on HIECS or Arab Barometer data | M1 | **not done** | selling a study built on these sources |
| DS-14 | an export audit: every export recorded with who exported it, when, and which sources it used | M1 | run records exist; per-export attribution is M1-17 | - |

## The licence conflict, stated plainly

HIECS microdata is distributed for research. Arab Barometer published figures are free to cite
with attribution; the respondent files are not ours. **Nothing in this repository clears a
commercial use of a study built on these sources, and DS-13 is not done.** The automated checks
can confirm that we have not implied otherwise; they cannot grant the clearance. See
[licences.md](licences.md) and [data-access.md](data-access.md).

## Re-identification safeguards in force

- Agent ids are `A-001`-style synthetic ids, assigned by position in the generated population and
  unrelated to any source id.
- No persona carries a pointer to a source record (DS-04).
- The ingestion pipeline drops the source id column before writing a processed file, and the
  processed file's missingness map is filtered so the column name itself does not leak.
- Published aggregates, not respondent data, back every number the calibrated-aggregate path uses.
- Human study payloads refuse respondent-level rows and identifier-like keys
  ([human-validation.md](../methodology/human-validation.md)).

## Signing

A sign-off names the person, the date and the commit. It is valid only for that commit: the
automated items are cheap to re-run, so they are re-run rather than assumed.

| Date | Commit | Automated items | Manual items confirmed | Signed |
| --- | --- | --- | --- | --- |
| - | - | 9/9 pass as of this commit | none | **unsigned** |
