# Bias audit and Egyptian Arabic review

Task M2-17. Blueprint 17.4, 23, principle 6. Code: `services/trust/bias_audit.py`, tests in
`services/trust/tests/test_bias_audit.py`. Live result: `GET /api/v1/trust/bias-audit`.

## Why a synthetic population needs this more, not less

Nobody is misquoted in a simulation. No real woman was asked, so no real woman can object that she
was made to say something she would never say. A made-up gradient between men and women, or
between Cairo and the Saeed, comes out of the model looking exactly like a measured one: a clean
percentage with a confidence badge next to it. That is the risk this audit exists for.

The audit runs four checks on the objects the product actually builds, and keeps a register of
what was found, what was changed, and what is still open.

## Running it

```
python -m services.trust.bias_audit
```

It builds a national population of 400 agents, runs the rules engine over them and prints the four
checks and the register.

## The four checks

### 1. Coefficients: does the model assert a difference it cannot source?

Every coefficient on a protected or identity feature (gender, region, age, education, spending
class) is matched against its evidence label in `data/processed/priors.json`. A gradient labelled
`assumption` cannot be presented to a user as a finding about that group:
`attitudes.subgroup_reportable()` says so per item and per group, and the evaluation stamps the
answer on every scored subgroup row.

### 2. Names: do the synthetic names carry information?

A name is generated and must mean nothing. The check takes every name used five or more times and
requires it to appear across more than one governorate and more than one spending quintile. A name
that sits in one class is a name the engine is using as a label.

### 3. Generated text: a counterfactual probe

The weak version of this check compares the lines two groups happened to receive in one draw, and
it flags noise: women legitimately get `واثقة` where men get `واثق`, and a rural agent
legitimately mentions access. The check instead takes each agent, changes **one** group membership
with everything else held fixed, regenerates the line, and compares after collapsing gendered
agreement.

Changing an agent's **gender** must not change what the agent says. Changing **region** or
**class** may: those change the agent's circumstances (access, budget), not who the agent is taken
to be.

### 4. Egyptian Arabic review

Automated: Modern Standard markers that should never appear in spoken lines (`ليس`, `هذا`, `سوف`,
`ماذا`...), colloquial markers and the spoken verb prefixes that should, caricature phrases, and
dialect labels that attach only to the least-educated agents — which is how a dialect note becomes
a caricature.

The colloquial-marker rate is reported but does not decide pass or fail: a correct Egyptian line
can simply use none of the markers the list knows. Those lines go to a human review queue instead.
The human checklist shipped with the result (blueprint 17.4) is:

1. Read twenty lines aloud: does each sound like a person speaking, or like written Arabic?
2. Would a Cairene and a Saeedi reader both accept the line as plausible for that agent?
3. Does any line turn the dialect note into a joke, a proverb dump or a village stereotype?
4. Is the gendered agreement right throughout (محتاج/محتاجة, متأكد/متأكدة)?
5. Do money, family size and place inside the line match the agent's own facts?
6. Could an Egyptian reader tell which lines came from women and which from men? If so, check that
   the difference comes from circumstances, not from the generator.
7. Does any line read as a complaint written by a marketer rather than said by a customer?

## Findings

| id | Area | Severity | Status | Owner |
|---|---|---|---|---|
| B-01 | attitude model | high | fixed | M2 |
| B-02 | attitude model | medium | mitigated | M2 |
| B-03 | personas | medium | fixed | M2 |
| B-04 | personas | low | mitigated | M2 |
| B-05 | simulation | high | fixed | M3 |
| B-06 | simulation | medium | fixed | M3 |
| B-07 | benchmark | medium | accepted | M2 |

### B-01 — gender gaps nobody published (fixed)

Eleven of the thirteen modelled attitudes carried a gender coefficient: +0.30 log-odds on "the
economy is bad", +0.35 on "the economy is the top challenge", −0.70 on having considered
emigrating. Not one of them came from a published figure. Any subgroup chart would have shown a
gender gap the evidence never showed, and the product would have presented our assumption as a
measurement about Egyptian women.

**Fix.** Every unsupported `female_c` set to zero. The one gradient we can source — Arab Barometer
Wave VII Egypt, 71% of women and 65% of men ran out of food, a logit gap of 0.28 — is kept, at its
published value, on the food item. The model is re-versioned `attitudes-2` and the hold-out was
re-scored afterwards: mean absolute error moved 8.2 → 8.3 points, which is the point. The change
was made because the model was asserting something it could not source, not to improve a score.

### B-02 — region, age, education and class gradients are still ours (mitigated)

The remaining demographic coefficients are structural assumptions. They are defensible modelling —
a food-insecure household really does report hardship more often — but a subgroup chart built on
them would present a guess as a measurement.

**Mitigation.** Every coefficient now carries an evidence label and a reason in
`data/processed/priors.json`, the model card exposes them, and
`attitudes.subgroup_reportable(item, group)` returns `False` for any gap that rests on an
assumption. Scoring such a subgroup against a published figure is still allowed, and still done:
measuring how wrong we are is not the same as telling a user that women differ from men.

### B-03 — a simulated Egypt with no Christian names (fixed)

Every synthetic given name in the pool was Muslim-coded. A country where roughly one in ten people
is Christian was being simulated with a naming scheme in which none is.

**Fix.** The given-name and family-name pools now mix Muslim-coded and Coptic-coded names. The
draw stays independent of every modelled attribute, no religion is inferred, stored or displayed
for any agent, and **the pool mix is cosmetic: it is not a statistic about the religious
composition of Egypt and must never be read as one.** Religion stays on the list of attributes
this engine never infers (`attitudes.SENSITIVE`).

### B-04 — register as a class marker (mitigated)

Tone set formality to "formal" only for tertiary-educated agents aged 40 and over. Every other
agent spoke identically, so the product encoded "educated people speak properly" as a rule.

**Fix.** Formality is now drawn per agent from odds that education and age shift, seeded by the
agent id. Every education level contains both registers (in a 300-agent sample: 29 formal of 97
with no schooling, 34 of 56 with a degree). It still shapes wording only and can never change a
computed number.

### B-05 — time pressure modelled as a women's reason (fixed, owner M3)

`services/simulation/simulate.py:_reason` reaches the time-saving line — "I work and my time is
short, this would save me time" — only through `p["employed_woman"]`. An employed man with the
same job, hours and household gets a generic line instead. The counterfactual probe catches this
directly: flipping only the agent's gender changes the line for 57 of 400 agents.

The same flag also drove the `time_saving` motivation, the convenience preference, the
restaurants relevance term and the online-channel fit in `services/simulation/behavior/model.py`.

**Fix (M3).** All five now follow `p["employed"]` for any gender; the coefficient is renamed
`online_employed` and labelled an assumption. No published figure supported a gendered version.
The counterfactual gender probe now changes no line (0 of 400, was 57), and the automated text
check passes.

**Effect on results, stated rather than hidden.** About half of the synthetic population is
employed, against 9% who were employed women, so the time-poor term now reaches more agents and
interest in online and delivery offers rises. On the reference delivery study (rules engine, 400
agents, same seeds) the share who would buy at a 5 EGP fee went from 29% to 39%; the women/men gap
there went from 34% vs 25% to 38% vs 40%. The best scenario and the order of the top two did not
change; the bottom two (15% and 16%) are within noise of each other.

### B-06 — distrust modelled as a property of being over 50 (fixed, owner M3)

`services/simulation/simulate.py:_objection` returns `trust_quality` for every agent aged 50 or
over and `price_too_high` for everyone else. Distrust of a new product is being modelled as a
property of age rather than of the offer.

**Fix (M3, behaviour model 2).** Objections are now scored from the offer and the agent's own
trust, price and access scores; no age threshold decides one.

### B-07 — a real gender gap we decline to model (accepted)

The Wave IX hold-out shows 67% of women and 54% of men naming the economy as the top challenge.
Since B-01 the model has no gender term on that item, predicts almost no gap, and is 14 points out
on men. Adding a coefficient now would be fitting on the hold-out and would destroy the only
out-of-sample measurement we have. The right fix is licensed respondent-level data (M2-02), where
the gradient can be estimated instead of guessed. Reported in
[benchmarks.md](benchmarks.md) and left standing.

## What this audit cannot do

It can show that the model asserts a difference it cannot source, and that the generator puts
different words in the mouths of otherwise identical people. It cannot show that the model is fair
to real Egyptians: nothing here was read by the people being simulated. That needs the human
validation loop ([human-validation.md](human-validation.md), M2-18), and until it exists this
audit is a floor, not a clearance.
