# Human validation loop

Task M2-18. Blueprint 7.8, 5.3 point 8. Code: `services/trust/human_validation.py`, tests in
`services/trust/tests/test_human_validation.py`. Live status:
`GET /api/v1/trust/human-validation`.

## Where this stands today

**No human study has been run. Nothing in this product has been checked against real people.**
The hold-out benchmark ([benchmarks.md](benchmarks.md)) compares the simulated population with
published survey percentages, which is a real out-of-sample test but a different one: it tells us
whether the model matches a national aggregate, not whether a simulated Egyptian answers a
question about *our client's offer* the way a real one would.

The status endpoint says this in those words, and will keep saying it until a study exists. The
module below is the scaffolding that makes the first study recordable in a way nobody can tidy up
afterwards.

## The recruitment process (to be approved before any fieldwork)

1. **Instrument.** The question is written in Egyptian Arabic and matches a modelled attitude key
   exactly. A question we do not model cannot be stored: `register_study` refuses it, because a
   comparison needs both sides.
2. **Recruitment.** A quota sample through a licensed field agency, quotas on governorate, urban
   or rural, gender and spending band, described in `sample_description`. No recruitment through
   the client's own customer list: those people are not the population, they are the converted.
3. **Approval.** An approval reference is recorded with the study (`approval_reference`), and a
   consent statement saying participants were told their answers feed a simulation. A study
   without both is refused at the door, not stored with a warning.
4. **Payment and burden.** Participants are paid at the agency's standard rate; the instrument is
   short enough to answer in under ten minutes.
5. **Data.** Only aggregate percentages and declared subgroup figures leave the agency. The module
   refuses a payload carrying respondent rows or anything that looks like an identifier
   (data-safety checklist DS-04).

## The splits, declared before any result exists

| Split | What it is for | Who may read it |
| --- | --- | --- |
| `calibration` | fitting model parameters | the modelling work, freely |
| `validation` | checking a fitted model while iterating | reporting and iteration |
| `test` | the final, once-only measurement | read once, with a recorded reason |

The split is declared when the study is registered, before a comparison exists, and there is no
API that moves a study between splits. `compare()` refuses a `test` study until
`open_test_set(study_id, reason)` is called; that writes an audit row, marks the study opened, and
a second attempt to open it raises. `weak_areas()` never reads an unopened test study, and lists
the ones it is holding.

The reason for that lock is the same as the reason the Arab Barometer hold-out is untouched: a
test set you can look at twice is a development set.

## What a comparison contains

`compare()` puts the real percentage next to the simulated percentage for the same question and
reports:

- the gap in points, and whether it clears the human study's own margin of error (the module
  computes that from the study's n: 60 people is roughly ±12 points, and it says so);
- the human side's recruitment, approval reference, method and fieldwork dates, carried with the
  number so it can never be quoted bare;
- subgroup rows where the study declared them, each carrying the same
  `reportable_as_a_group_finding` flag the bias audit introduced, so an unsourced subgroup
  difference stays unreportable even when a human study is in front of it.

`weak_areas()` ranks the comparisons by absolute gap. Those are the questions where the model is
furthest from the people who were asked, and they are what a report should say first.

## What a comparison does not license

The simulated side is still not evidence about Egypt. A good match on one question with 60 people
in one governorate means the model and those 60 people agree on that question. The label shipped
with every comparison says this, and the confidence rubric
([confidence.md](confidence.md)) does not raise a study's confidence on the strength of a single
human comparison.

## Recording the first study

```python
from services.trust import human_validation as H

H.register_study({
    "question_key": "could_not_afford_food_30d",
    "question_text": "خلال آخر 30 يوم، حصل إن الأكل خلص قبل ما يبقى فيه فلوس؟",
    "instrument": "single yes/no question, read aloud in Egyptian Arabic",
    "recruitment": "quota sample through <agency>, quotas on area, gender and spending band",
    "approval_reference": "<approval id>",
    "consent_statement": "participants were told the answers feed a simulation and consented",
    "sample_description": "<n> adults, <governorate>, urban and rural quota",
    "fieldwork_start": "YYYY-MM-DD", "fieldwork_end": "YYYY-MM-DD",
    "method": "face to face", "n": 0, "split": "validation", "observed": 0.0,
    "subgroups": [{"group": "gender", "level": "female", "observed": 0.0, "n": 0}],
})
```

Or `POST /api/v1/trust/human-validation/studies` with the same payload.
