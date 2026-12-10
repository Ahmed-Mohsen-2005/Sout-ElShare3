# Confidence rubric v2 (task M2-11; blueprint 7.8)

Owner: M2. Code: [`services/trust/confidence.py`](../../services/trust/confidence.py). Served at
`/api/v1/trust/confidence/rubric`.

Blueprint 7.8: labels "must not be arbitrary visual decoration". So a label here is never written
by hand and never chosen for presentation. It is the share of checks a result passes, each check
reports why it passed or failed, and the reasons are what the UI and the report show.

v1 (10 Dec) scored a result only on its own precision. v2 adds what the hold-out benchmark
(M2-09, M2-10) now provides: how close the model is to real survey answers, whether the audience
has enough evidence behind it, and which sampling method drew the sample.

## Scoring

`share = points / checks`. **85% or more is higher, 55% or more is moderate, below that is low.**
A ceiling can lower a label; nothing can raise it.

### Scenario result (8 checks)

| Check | Passes when |
|---|---|
| sample size | 100 or more agents |
| repeat stability | SD of the headline across repeated runs is 5 points or less |
| category data | the category's budget share is published data, not an assumption |
| no herding | opinions did not collapse toward each other |
| precision | the 95% bootstrap interval is narrower than 20 points |
| benchmark coverage | 10 or more hold-out questions can be scored |
| benchmark accuracy | hold-out mean absolute error is 10 points or less |
| audience coverage | the audience raised no thin-frame or rare-audience warning |

Minus 2 points when the scenario changes the ad message and the engine cannot read text.

### Benchmark question (5 checks)

inside the survey's margin of error; error 10 points or less; the intercept is anchored on a
published figure rather than a structural prior; stable across repeated populations; the agents
did not all give the same answer.

### Segment (3 checks)

30 or more agents in the segment; the benchmark's subgroup error gap is 10 points or less; a
hold-out benchmark exists at all.

### Recommendation

The weakest label among everything the recommendation rests on. A recommendation that names no
evidence is `low`.

## The ceiling

`higher` requires **all** of:

- hold-out mean absolute error under 5%,
- 60% of scored questions inside the survey's own margin of error,
- a sample drawn from licensed microdata.

Today the benchmark is 8.2 points with 4 of 13 inside the margin, and the sampler is the
calibrated-aggregate fallback. **So the ceiling is `moderate`, and a result that passes all eight
checks still reads "moderate", with both ceiling reasons printed.** That is the rubric doing its
job: the product does not get to flatter itself while the evidence says otherwise.

With no benchmark at all the ceiling is `low`.

## Where the thresholds live

In `confidence.T`, one dictionary, so this page and the code cannot drift apart. Changing a
threshold is a visible change to the rubric and needs the version bumped.
