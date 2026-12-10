# services/simulation (owner: M3)

Consumer simulation: behaviour model, consumer agents, social influence, scenarios and creative tests.
Blueprint sections 7.4-7.6, 7.9, 9.4, 10. Every number here is simulated and uncalibrated until benchmarks
and pilot data exist (M2-09/M2-18); outputs say so.

## Layers (blueprint 10.1)

| Layer | Module | Who decides |
|---|---|---|
| 3. Individual decision | `behavior/model.py` | Transparent score model (behaviour model 2) |
| 4. Social influence | `social/graph.py`, `social/dynamics.py` | Explicit update rule with herding control |
| 6. Explanation | `consumers/templates.py`, `consumers/explain.py` | Rule templates, or Claude through `services.llm` |

The engine name (`rules` / `llm`) only chooses who writes the words. Numbers are identical for both engines
with the same seed; `tests/test_explain.py::test_llm_text_cannot_change_any_number` enforces it.

## Behaviour model 2

```
u = fit(persona, offer) + noise - pain(persona, offer, price) + extra_terms(persona, offer)
pain = price_sensitivity x (0.9 price/scale + 2.5 burden + 0.8 gap)
stated intent = clamp(round(3 + 1.1 u), 1, 5)      interested <=> intent >= 4
```

- With only the original offer fields (price, unit, channel, reference price), `u` equals behaviour model 1
  exactly (`test_model_2_equals_model_1_on_the_original_offer_fields`).
- `extra_terms` covers the scenario variables of blueprint 7.4: delivery fee and speed, return policy,
  pack size (with a liquidity penalty for food-insecure households), quality claim, product feature,
  packaging, brand familiarity, competitor price, income and price-level shocks, positioning and creative
  quality. Each term is zero when its variable is not set; signs are unit-tested.
- Every coefficient is in `Coefficients`, with the reason next to it. All are **assumptions** (status
  `assumption`), not estimates. `with_coefficients(...)` perturbs them for sensitivity analysis.
- Persona traits (price sensitivity, trust propensity, convenience preference, quality/value priority,
  category familiarity, susceptibility) are model variables with their formula in `TRAIT_METHODS`; they map
  to the `PersonaState` / `StateVariable` schema through `traits_state()`.
- Scores (0-1): interest, perceived value, quality, trust, comprehension (only with a creative), brand
  preference / switching (only with a current alternative), retention (not for one-time purchases).
  A score the model cannot support is `null`, never invented.
- Objections and motivations are ranked from the model's own terms (driver decomposition), so the
  explanation always matches the numbers.
- Willingness to pay: bisection on the utility for the highest price that keeps intent >= 4; method,
  evidence and `uncalibrated` status travel with every value (blueprint 10.2).
- Randomness: `rng.stream(seed, ...)`; stream keys never include the scenario, so every scenario of a run
  uses the same draws per agent (common random numbers, blueprint 10.3).

## Social engine v2 (M3-05)

The graph is **modelled, not measured** (every edge has `status: assumption`). Ties come from the
population's homophily-weighted `friends` lists, typed by explicit rules (community, friend, interest,
acquaintance); the top 10% most connected agents are opinion leaders whose outgoing ties become `influence`
edges with 1.5x weight. Directed weight = type weight x (0.5 + 0.5 x homophily) x leader bonus.

Each word-of-mouth round applies the rule documented at the top of `social/dynamics.py`: exposure
probability from the tie weight, trust-weighted signal with negativity bias and repeated-exposure decay,
susceptibility reduced by the strength of the agent's first opinion, a household pull toward the noise-free
evaluation, then Friedkin-Johnsen anchoring (lambda 0.4) and at most one intent point per round. Every
change records its cause (word of mouth from named agents, household discussion, anchoring or model noise)
in `state.change_reason`, and its wording is rewritten. Constants are in `dynamics.CONSTANTS`; each term
has a unit test with hand-built personas (`tests/test_social.py`).

## Scenario engine v2 (M3-04)

`scenarios/types.py` registers the 16 scenario types of blueprint 7.4 and the offer variables each one owns.
`validate()` rejects out-of-range values, changes to study-defining fields (product, category, unit, use
frequency), and any changed variable that the declared types do not own: non-tested variables stay fixed.
`scenarios/engine.py`:

    briefs = build_briefs(base_offer, scenarios, context)      # validated, content-hash versioned
    result = await run_scenarios(people, briefs, rounds=3, repeats=3, seed=7)

runs every scenario on the same population with common random numbers, repeats each with new behavioural
seeds (mean, SD, min, max per metric), compares each alternative with the baseline by a paired bootstrap over
the same agents, and ranks scenarios by mean stated intent with the share of repeats that agree on the top.

## Social outputs (M3-06)

`social/metrics.py` computes, from stored rounds and the graph only: initial vs final sentiment and intent,
opinion-change rate with the mix of causes, positive/negative word of mouth per round, propagation paths
(k moved j, then j moved i), influential nodes (degree, out-strength, eigenvector, Brandes betweenness, times
named as a cause, downstream reach), communities (seeded weighted label propagation) with their intent and
change, polarization and disagreement on ties, stability (stable / changed once / flip-flop / still moving)
and per-round replay frames. `summarize()` adds them as `summary["social"]`; `social_records()` and
`round_stats()` return `SocialEdge`, `OpinionState` and `RoundStat` rows.

## LLM explanation layer (M3-02)

`consumers/explain.py` sends agents in batches (`SES_EXPLAIN_BATCH`, default 8) to the `consumer` role
(Claude Haiku 5.5) through `services.llm.get_provider()`, so cost, tokens and prompt versions are tracked by
M1-10. Round 0 explains every agent; later rounds explain only agents whose intent changed. Explanations
are cached per persona and computed result. The mismatch check rejects text that contradicts the computed
decision, commits to the opposite action, or cites a number absent from the agent's prompt; a rejected text
is replaced by the rule template and flagged in `text_flags`.

## Contract (M3-01)

Each round stores a compact reaction per agent (legacy keys + `scores`, `objections`, `motivations`,
`info_needs`, `flags`, `text_engine`, `state`). `consumers/contract.py` converts it to the shared v1
`StructuredResponse`, `AgentReaction` and `OpinionState` without re-deriving anything.

## Creative intelligence (M3-11, `creative/`)
`assess(creative, engine="rules"|"llm")` returns the `brief["creative"]` dict the behaviour model reads.
Step 1, observations: rules cues from text (benefit, proof, superlative, emotion, urgency, jargon, price, Latin and
Franco-Arabic mixing, long sentences); with `engine="llm"` Claude also lists claims (supported or not), confusing
phrases, interpretations, image observations (vision content block) and copy suggestions. Step 2, numbers: a fixed
rubric (`score`, version `creative-rubric-1.0`) turns observation counts into 0-1 dimensions, so the LLM never sets a
score. `memorability_proxy` is a labelled proxy. `apply_fatigue(a, exposures)` shrinks persuasive dimensions toward
neutral (assumed wear-out rate). `compare_creatives(people, base_offer, creatives, context)` runs 2-6 creatives as
scenarios on the same population and random draws and returns dimensions, stated intent with intervals, paired
differences, segment reaction (intent and comprehension), confusing phrases, interpretations, suggestions and
limitations.

## Parallel Egypt / alternate futures (M3-12, `scenarios/futures.py`)
`run_futures(people, base_offer, context, futures=[...], magnitudes={...})` runs the baseline and up to five
hypothetical futures (higher price pressure, lower purchasing power, competitor promotion, better delivery
availability, different positioning) on the same population and random draws. Each future lists its changed
variables and plain-language assumptions and is labelled "hypothetical, not a forecast"; observed data provenance
is reported separately and is the same in every future. Each future with a magnitude is re-run at 0.5x and 1.5x
(sensitivity). The price scale is pinned to the study's price so the baseline does not depend on the futures
chosen. A real-income fall raises price pain by (1/budget multiplier)^`income_price_elasticity` (0.5, assumption).
## Video concept / storyboard (M3-13, `creative/storyboard.py`)
A creative may carry `storyboard` (scenes with on-screen `text`, `voiceover`, `visual`, `duration_s`) and up to six
key `frames` (images, read by Claude vision with `engine="llm"`). Storyboard words feed the text cues; timing cues
(brand first appearing late or never, voiceover faster than 2.5 words a second, length over 30 s) adjust the
rubric (`+storyboard-1.0`) and add suggestions. Video files are not read: the concept is tested as storyboarded.
