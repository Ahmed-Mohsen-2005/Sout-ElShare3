# Sout El Share3 (صوت الشارع): A Multi-Agent Simulation of the Egyptian Consumer

Dec 8, 2026 · @Ahmed Mohsen

## Executive summary

Sout El Share3 ("Voice of the Street") lets any Egyptian business test a product, price, ad or policy on hundreds of AI agents that behave like real Egyptians, and get a report in under an hour instead of weeks.

Each agent is a synthetic Egyptian consumer built from public, nationally representative household data (CAPMAS HIECS 2021/2022). Agents react in Egyptian Arabic, talk to each other through a simulated social network, and change their minds as opinions spread. A team of orchestration agents then turns the simulation into decisions: who buys, at what price, why others refuse, and how each governorate and income group differs.

- **Track:** Agentic AI and Autonomous Intelligent Systems.
- **Users:** startups, small brands, marketing agencies and FMCG marketing teams in Egypt.
- **Data:** public microdata only (CAPMAS HIECS via ERF, Arab Barometer). No private data, no institutional approval, no legal dependency.
- **Proof of trust:** agents answer real Arab Barometer questions and are scored against how real Egyptians answered.
- **Business:** monthly SaaS subscription plus pay-per-simulation, in a category that globally attracted at least $386M of investment.
- **Gap:** global synthetic-research platforms exist, but no product models the Egyptian consumer, in Egyptian Arabic, on Egyptian data.

## Problem

Egyptian businesses launch products, prices and campaigns mostly on gut feeling, because real consumer research is too slow and too expensive for most of them.

- **Slow:** a classic survey or focus-group study takes weeks to recruit, field and analyse. A startup or a small brand cannot wait that long before a launch or a price change.
- **Expensive:** professional research agencies price studies for large FMCG companies. Startups, Instagram brands and small agencies are priced out entirely.
- **One shot:** a study tests one or two concepts. Teams cannot try 20 price points or 10 ad versions and keep the best.
- **Fast-moving market:** after repeated currency devaluations and inflation, Egyptian price sensitivity changes quickly, so last year's research is often stale.
- **Western-centric AI tools:** global synthetic-research platforms are built and validated on US and European populations. Research on synthetic personas has focused mainly on Western countries, with limited MENA participation, and simply writing "Egyptian consumer" into a prompt does not capture how Egyptians decide.

The result: money is spent on launches and ads that fail for reasons that could have been predicted, such as a delivery fee that is 5 EGP too high or a message that does not land outside Cairo.

## Solution and user journey

The user describes an idea in plain Egyptian Arabic or English; Sout El Share3 builds a synthetic slice of Egypt, runs the idea through it, and returns a decision-ready report.

1. **Describe the idea.** Example: "A grocery delivery app in Mansoura, delivery fee 10 EGP, targeting families." The user can attach an ad image, a product photo or a price list.
2. **Choose the audience.** Governorates, urban or rural, age range, income band, household type. Defaults to a nationally representative sample.
3. **Population is built.** The Persona Agent samples 200–1,000 households from HIECS microdata and turns each into an agent with a name, family, budget, habits and voice.
4. **First reactions.** Every agent sees the offer and decides: interested, maybe or no, with a reason in its own words and a willingness to pay.
5. **Word of mouth.** Over 3 rounds, agents share opinions with neighbours, family and friends in a social graph. Some change their minds; complaints and praise spread.
6. **Report.** Adoption by segment, price acceptance curve, top objections, best and worst governorates, verbatim Egyptian-Arabic quotes, and recommended changes.
7. **Iterate.** The user changes one variable (fee 10 → 5 EGP, new slogan) and re-runs. Results appear side by side.
8. **Trust score.** Every report shows how closely this population matched real Egyptians on Arab Barometer benchmark questions, and flags low-confidence segments.

## Multi-agent architecture

One orchestrator plans each study and delegates to five specialist agents; the Simulator runs a crowd of 300 consumer agents that influence each other.

&#91;embedded content: agent architecture · 1 orchestrator, 5 specialist agents, 1 crowd\]

Dashed boxes are public datasets. Agents communicate through a shared typed state, and every crowd reaction is stored as structured JSON.

| Agent | Role | Input | Output |
| --- | --- | --- | --- |
| Orchestrator | Plans the study, picks sample size and rounds, routes work, retries failures | User brief, audience | Study plan, final report |
| Brief agent | Turns free text and images into a structured offer | Text, image, price list | Product, price, channel, target, variants to test |
| Persona agent | Builds the synthetic population | HIECS microdata, Arab Barometer traits, filters | 200–1,000 persona profiles and a social graph |
| Simulator | Runs reaction and word-of-mouth rounds, price sweeps and A/B variants | Offer, personas, graph | JSON reactions per agent per round |
| Consumer agents | Each acts as one Egyptian household member | Own persona, offer, friends' opinions | Decision, intent, willingness to pay, reason, share or not |
| Analyst agent | Aggregates, segments, clusters objections, writes recommendations | All reactions | Charts, themes, quotes, recommendations |
| Trust agent | Benchmarks the population on hold-out Arab Barometer questions, flags weak segments | Personas, benchmark questions | Error score, confidence flags |

## Features

Features are grouped into seven modules; the MVP column marks what the hackathon demo ships.

| Module | Feature | What it does | MVP |
| --- | --- | --- | --- |
| Brief | Natural-language brief | Accepts the idea in Egyptian Arabic, English or Franco; extracts product, price, channel, target | Yes |
| Brief | Multimodal input | Reads an ad image, packaging photo or menu and passes a description to agents | Yes |
| Brief | Templates | Ready briefs: price test, ad test, new product, app feature, rebrand | Later |
| Population | Representative sampling | Samples households from HIECS 2021/2022 weighted microdata | Yes |
| Population | Audience filters | Governorate, urban/rural, age, income band, household size, occupation | Yes |
| Population | Persona cards | Each agent has a profile card: name, family, budget, habits, media use | Yes |
| Population | Custom segments | Business uploads its own customer profile to bias the sample | Later |
| Simulation | Individual reaction | Each agent decides interest, purchase intent (1–5), willingness to pay, reason | Yes |
| Simulation | Word-of-mouth rounds | Agents share opinions over a social graph for 3+ rounds; opinions shift | Yes |
| Simulation | Price sweep | Runs the same offer at several prices and builds an acceptance curve | Yes |
| Simulation | A/B concept test | Two ads, names or offers tested on the same population | Yes |
| Simulation | Competitor context | Agents compare the offer to named alternatives they already use | Later |
| Simulation | Shock events | Inject "price rise of 20%" or "competitor discount" mid-simulation | Later |
| Insight | Segment dashboard | Adoption and intent by governorate, income, age, gender | Yes |
| Insight | Objection mining | Clusters reasons for refusal and ranks them by frequency | Yes |
| Insight | Verbatim quotes | Representative Egyptian-Arabic quotes per segment | Yes |
| Insight | Recommendations | Concrete changes, e.g. lower fee, different message for Upper Egypt | Yes |
| Insight | Synthetic focus group | Live chat with 6–8 selected agents to ask follow-up questions | Later |
| Trust | Benchmark score | Error vs real Arab Barometer answers for the sampled population | Yes |
| Trust | Confidence flags | Marks segments with few agents or high disagreement | Yes |
| Trust | Backtesting | Re-simulates a past public event and compares to the real outcome | Later |
| Trust | Client calibration | Tunes agents on a client's past sales or campaign results | Later |
| Workspace | History and compare | Saves runs, compares versions side by side | Yes |
| Workspace | Export | PDF and slide-ready summary of each run | Later |
| Workspace | API | Agencies run simulations from their own tools | Later |

## Data sources and persona engine

All data is public, free and nationally representative; no private customer data or institutional partnership is needed.

| Source | What it contains | Used for | Access |
| --- | --- | --- | --- |
| [CAPMAS HIECS 2021/2022 via ERF OAMDI](https://www.erfdataportal.com/index.php/catalog/309) | Household-level income, expenditure, dwelling, assets, household composition, head and spouse characteristics | Building each agent: budget, family, region, spending shares | Free microdata after registration on the ERF portal ([OAMDI](https://erf.org.eg/oamdi/)) |
| [Arab Barometer, Wave VII (2021–2022), Egypt](https://www.arabbarometer.org/survey-data/data-downloads/) | Individual attitudes on economy, media use, trust, coping with prices | Attitude layer of personas and the accuracy benchmark | Free download after a short form |
| [Arab Barometer Wave IX Egypt report](https://www.arabbarometer.org/wp-content/uploads/Arab-Barometer-Wave-9-Egypt-Public-Opinion-Report-En-.pdf) | Face-to-face survey of 1,225 Egyptians, Sept 2025, margin of error ±3 points | Up-to-date sanity checks on economic mood and media habits | Public PDF; microdata to be released |
| CAPMAS published HIECS tables | Average household expenditure and income by region | Fallback if microdata registration is delayed | Public PDFs on the ERF portal |

### How a persona is built

1. **Sample a household** from HIECS with its survey weight, filtered by the user's audience.
2. **Derive facts:** governorate, urban/rural, household size, number of children, income band, share spent on food, transport and education, durable goods owned.
3. **Add attitudes:** match the household to similar Arab Barometer respondents (age, region, education) and inherit attitude traits such as price anxiety, trust in brands and main news source.
4. **Add a voice:** an LLM writes a short first-person profile in Egyptian Arabic, constrained to the facts above. It may not invent income or family facts.
5. **Place in the network:** connect the agent to 5–15 others, weighted toward the same area and similar age, plus a few cross-region ties.

Personas hold no real names or identifiers: HIECS and Arab Barometer are anonymised, and generated names are synthetic.

## Validation and accuracy

Every result is checked against how real Egyptians answered, because the main known weakness of synthetic respondents is overconfidence and too little diversity.

**Known limits from published research:**

- [Pew Research Center (Sept 2026)](https://www.pewresearch.org/wp-content/uploads/sites/20/2026/09/pl_2026.09.30_silicon-samples_report.pdf) concluded that AI respondents are not yet an adequate replacement for traditional polling on broad public topics, and that they [exaggerate subgroup differences](https://www.pewresearch.org/data-labs/2026/09/30/how-well-synthetic-samples-replicate-public-opinion.md).
- A [Strategy& study in three Gulf countries](https://www.strategyand.pwc.com/m1/en/ideation-center/publications/can-ai-read-the-room.html) found AI captured overall sentiment better than the diversity of opinion, and that simple personas were nearly as effective as detailed ones.
- A study reported by [CNBC Arabia](https://cnbcarabia.com/159605/2026/10/11/%D8%B2%D8%A8%D8%A7%D8%A6%D9%86-%D9%85%D9%86-%D8%B5%D9%86%D8%B9-%D8%A7%D9%84%D8%B0%D9%83%D8%A7%D8%A1-%D8%A7%D9%84%D8%A7%D8%B5%D8%B7%D9%86%D8%A7%D8%B9%D9%8A..-%D9%87%D9%84-%D9%8A%D8%B9%D8%B1%D9%81%D9%88%D9%86-%D9%83%D9%85-%D9%86%D8%B1%D9%8A%D8%AF-%D8%A3%D9%86-%D9%86%D8%AF%D9%81%D8%B9%D8%9F) found AI willingness-to-pay estimates about 27% below human answers in one product test.

**Our validation protocol:**

1. **Hold-out benchmark.** Pick 20–30 Arab Barometer Wave VII questions about economy, prices and media that were not used to build personas.
2. **Ask the agents.** The sampled population answers the same questions in the same wording.
3. **Score.** Compare answer distributions per question: mean absolute error in percentage points, overall and per region and age group.
4. **Diversity check.** Measure the spread of agent answers vs humans to catch "everyone agrees" bias.
5. **Correct.** Adjust persona prompts, sampling temperature and post-stratification weights until error drops; report the final score on every run.
6. **Calibrate price.** Apply a correction factor to willingness-to-pay, starting from published gaps and refined with client data.

**Positioning:** results are directional screening, not a replacement for final fieldwork. A team tests 20 ideas in a day, then pays for real research only on the best 2. The demo will show the actual benchmark error, not a claimed accuracy figure.

## Technical implementation

The system is a Python backend running an agent graph, with a fast LLM for the crowd and a stronger LLM for orchestration and analysis.

| Layer | Choice | Notes |
| --- | --- | --- |
| Orchestration | LangGraph (or CrewAI) | Typed state passed between Brief, Persona, Simulation, Analyst and Trust agents |
| Crowd agents | Fast, low-cost LLM via API, async batched calls | One call per agent per round; 300 agents × 3 rounds ≈ 1,000 calls per run |
| Orchestrator and analyst | Stronger LLM | Brief parsing, objection clustering, recommendations |
| Data | pandas over HIECS and Arab Barometer files | Weighted sampling, post-stratification |
| Social graph | networkx | Small-world graph with regional clustering |
| Clustering | Sentence embeddings + k-means | Groups objections and quotes into themes |
| Storage | SQLite (MVP), Postgres later | Runs, personas, results |
| API | FastAPI | /brief, /simulate, /report, /benchmark |
| Frontend | Streamlit (MVP) or React | Egypt map, segment charts, quote wall, run comparison |
| Speech (optional) | Arabic TTS | Plays sample agent quotes aloud in the demo |

**Agent output contract.** Every crowd agent returns strict JSON so results can be counted, not just read:

```json
{"agent_id": "A-0147", "round": 2, "decision": "maybe", "intent": 3, "wtp_egp": 7, "reason": "التوصيل بـ 10 غالي، بس لو فيه عرض أول طلب هجرب", "influenced_by": ["A-0032"], "shares_with_friends": true}
```

**Cost and speed.** With a low-cost model and parallel calls, one 300-agent run is expected to finish in a few minutes at a cost of cents to low single-digit dollars; exact figures will be measured during the build.

**Reproducibility.** Each run stores its random seed, persona sample and model versions, so a result can be re-run and audited.

## Hackathon MVP and demo

The submission ships one complete flow, a price test with word of mouth and a trust score, working end to end on 300 agents.

**MVP scope:** brief parsing, HIECS-based persona sampling, individual reactions, 3 word-of-mouth rounds, price sweep, segment dashboard on an Egypt map, objection clusters, quotes, Arab Barometer benchmark score, run comparison.

**Out of scope for the MVP:** custom client data, focus-group chat, backtesting, export, API.

### Build plan (application deadline 10 Dec 2026)

| When | Work | Owner |
| --- | --- | --- |
| 8 Dec | Email team, mentor and track to the organiser; download Arab Barometer; register on ERF portal; persona sampler; first single-round simulation | TBD |
| 9 Dec, morning | Social graph and 3 rounds; price sweep; JSON contract and aggregation | TBD |
| 9 Dec, evening | Dashboard: map, segments, objections, quotes; benchmark run and score | TBD |
| 10 Dec | Record the 5-minute demo video; finish proposal in the official template; GitHub repo; submit | TBD |
| 18–28 Dec (if qualified) | Focus-group chat, A/B ad test with image input, polish for the live final on 28–29 Dec | TBD |

### 5-minute demo script

1. **0:00–0:30 — Hook.** "Egyptian brands spend millions on launches they never tested. What if you could ask 300 Egyptians first, in an hour?"
2. **0:30–1:15 — Brief.** Type: grocery delivery app in Mansoura, 10 EGP fee, families. Show the audience filter.
3. **1:15–2:15 — Population.** 300 agents light up on the Egypt map. Open two persona cards: a mother of three in Mansoura, a university student in Cairo.
4. **2:15–3:15 — Simulation.** Live feed of reactions in Egyptian Arabic; round 2 shows opinions spreading and some agents switching from "maybe" to "no".
5. **3:15–4:00 — Iterate.** Drop fee to 5 EGP, re-run, compare adoption side by side; show the price curve.
6. **4:00–4:40 — Trust.** Benchmark panel: agent answers vs real Arab Barometer answers, with the measured error.
7. **4:40–5:00 — Close.** Business model and the line: "Test 20 ideas today, pay for real research only on the best two."

## Market and competition

The category is proven and funded globally, but searches in Arabic and English found no product built for the Egyptian consumer.

- **Market size:** generative-AI simulation tools are expected to disrupt the [$140B market research industry](https://www.success.com/blog/ai-simulation-marketing-technology-2026).
- **Investor interest:** synthetic respondents and behavioural simulation attracted [at least $386M](https://newmarketpitch.com/blogs/news/ai-powered-market-research-list-deals) across tracked deals.

| Player | Where | What it does | Gap vs Sout El Share3 |
| --- | --- | --- | --- |
| [Aaru](https://vault.com/blogs/consult-this-consulting-careers-news-and-views/why-ey-is-experimenting-with-ai-synthetic-consumers-for-strategy-work) | US | AI agents simulate populations for strategy and research | US-focused, no Egyptian data or dialect |
| [SYMAR](https://www.symar.ai/) | Global | Synthetic surveys, interviews, focus groups | Generic personas, not grounded in Egyptian microdata |
| [Artificial Societies](https://siliconangle.com/2025/07/30/ai-startup-artificial-societies-simulates-behavior-target-audiences-speed-market-research/) | UK | Societal simulator for content and audience testing | Western audiences, social-media focus |
| [DoppelIQ](https://www.ai-market-watch.com/company/doppeliq) | US, India, Jeddah | Customer digital twins from a client's first-party data | Needs client data; no Egypt or Egyptian-Arabic offering found |
| Traditional agencies in Egypt | Egypt | Surveys and focus groups | Weeks per study, priced for large companies |

**Differentiation:**

1. Personas grounded in Egyptian household microdata, not prompts.
2. Native Egyptian-Arabic reasoning and quotes, by governorate.
3. Word-of-mouth simulation between agents, not isolated respondents.
4. A published trust score against real Egyptian survey answers on every run.
5. Pricing a startup or small brand can afford.

Open question: a stealth or unlisted Egyptian competitor cannot be ruled out by web search alone.

## Business model and go-to-market

Revenue is recurring B2B SaaS: customers test new ideas every month, so usage repeats.

| Plan | Customer | Includes | Pricing logic |
| --- | --- | --- | --- |
| Starter | Startups, Instagram brands | A few simulations a month, up to 300 agents | Low monthly fee in EGP, far below one traditional study |
| Pro | Marketing agencies, growing brands | More runs, 1,000 agents, A/B and price sweeps, export | Per-seat monthly fee |
| Enterprise | FMCG, telecom, banks | Custom segments, client-data calibration, API, support | Annual contract |
| Pay-per-run | Occasional users | Single simulation | Fixed price per run |

Exact prices will be set after customer interviews; the open question is willingness to pay among Egyptian startups.

**Go-to-market:**

1. **Startup ecosystem first:** incubators and accelerators, where founders must validate ideas before pitching.
2. **Agencies as multipliers:** one agency uses it for many clients, and shows the reports in pitches.
3. **Free benchmark reports:** publish a monthly "Egyptian consumer pulse" built on the simulator to earn attention and trust.
4. **Enterprise later:** after a track record of backtests and calibrated client cases.

**Unit economics:** the main variable cost is LLM calls per run, which falls as models get cheaper; gross margin should stay high for a software product.

## Impact and fit with the hackathon

The project fits the Agentic AI track directly and competes for three of the four special awards.

| Criterion | How Sout El Share3 meets it |
| --- | --- |
| Agentic AI track | Agents reason (persona decisions), plan (orchestrator builds the study), use tools (data sampling, graph, clustering), act autonomously over rounds, and collaborate and influence each other |
| Theme: AI for Sustainable Innovation | Fewer failed launches means less wasted production, inventory and ad spend; small businesses survive longer |
| Best Arabic AI Solution | Native Egyptian-Arabic agents, quotes and briefs; built on Egyptian data |
| Best Innovation | First consumer simulator grounded in Egyptian microdata, with a public trust score |
| Best Social Impact Project | Gives startups and small brands research that only large companies could afford; can test public messages (health, savings) before launch |

**Social uses beyond business:** NGOs and public-interest campaigns can pre-test awareness messages across governorates and income groups before spending scarce budgets.

## Risks, ethics and mitigations

The largest risk is trust in accuracy; every other risk is operational.

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Synthetic answers differ from real people | Wrong business decisions | Benchmark score on every run, confidence flags, positioning as screening, calibration with client outcomes |
| Agents too uniform or too extreme | False certainty | Diversity check vs Arab Barometer spread; temperature and persona variation; post-stratification |
| LLM stereotypes about regions or classes | Biased or offensive outputs | Facts constrained to microdata; bias review prompts; audit of quotes per segment; banned-stereotype list |
| Willingness-to-pay underestimated | Prices set too low | Correction factor, refined by backtests and client data |
| HIECS data is from 2021/2022 | Budgets out of date after inflation | Inflate money values with official CPI; use Wave IX 2025 findings for mood |
| ERF registration delay | Persona build blocked | Fallback to published HIECS averages tables for the MVP |
| LLM cost at scale | Lower margins | Small models for the crowd, caching, fewer rounds for quick runs |
| Misuse for political manipulation | Reputational and social harm | Terms of use exclude political campaign targeting; review of sensitive briefs |

**Privacy:** no personal data is collected. Source datasets are anonymised; client uploads are optional and stay in the client's workspace.

## Roadmap and team

The path runs from hackathon demo to a calibrated product with paying pilot customers in about a year.

1. **Hackathon (Dec 2026):** working MVP, benchmark score, demo video, live final on 28–29 Dec.
2. **Pilot (Q1 2027):** 5–10 pilot users from startups and agencies; collect feedback; add focus-group chat and A/B image tests.
3. **Calibration (Q2 2027):** backtests on public past events; first client-data calibrations; publish accuracy results.
4. **Launch (H2 2027):** paid Starter and Pro plans; monthly Egyptian consumer pulse report; API for agencies.
5. **Expansion (2028):** other Arab markets with Arab Barometer coverage, such as Jordan, Morocco and Tunisia.

### Team

| Role | Name | Student ID | Responsibility |
| --- | --- | --- | --- |
| Team lead, AI and agents | TBD | TBD | Agent graph, prompts, simulation |
| Data | TBD | TBD | HIECS and Arab Barometer processing, sampling, benchmark |
| Frontend and demo | TBD | TBD | Dashboard, map, demo video |
| Business and pitch (optional) | TBD | TBD | Proposal, market, pricing |
| Faculty mentor | TBD (PhD or TA) | — | Guidance and review |

Open question: team names, IDs and mentor must be confirmed before emailing the organiser and Ms. Nour for the Dean's letter.

## Sources

- [ERF Data Portal — HIECS 2021/2022](https://www.erfdataportal.com/index.php/catalog/309)
- [ERF — About OAMDI](https://erf.org.eg/oamdi/)
- [Arab Barometer — Data downloads](https://www.arabbarometer.org/survey-data/data-downloads/)
- [Arab Barometer Wave IX — Egypt report (March 2026)](https://www.arabbarometer.org/wp-content/uploads/Arab-Barometer-Wave-9-Egypt-Public-Opinion-Report-En-.pdf)
- [Pew Research Center — Silicon samples report (Sept 2026)](https://www.pewresearch.org/wp-content/uploads/sites/20/2026/09/pl_2026.09.30_silicon-samples_report.pdf)
- [Pew Research Center — How well synthetic samples replicate public opinion](https://www.pewresearch.org/data-labs/2026/09/30/how-well-synthetic-samples-replicate-public-opinion.md)
- [Strategy& — Can AI read the room?](https://www.strategyand.pwc.com/m1/en/ideation-center/publications/can-ai-read-the-room.html)
- [CNBC Arabia — AI-made customers and willingness to pay](https://cnbcarabia.com/159605/2026/10/11/%D8%B2%D8%A8%D8%A7%D8%A6%D9%86-%D9%85%D9%86-%D8%B5%D9%86%D8%B9-%D8%A7%D9%84%D8%B0%D9%83%D8%A7%D8%A1-%D8%A7%D9%84%D8%A7%D8%B5%D8%B7%D9%86%D8%A7%D8%B9%D9%8A..-%D9%87%D9%84-%D9%8A%D8%B9%D8%B1%D9%81%D9%88%D9%86-%D9%83%D9%85-%D9%86%D8%B1%D9%8A%D8%AF-%D8%A3%D9%86-%D9%86%D8%AF%D9%81%D8%B9%D8%9F)
- [SUCCESS — AI simulation and the $140B research industry](https://www.success.com/blog/ai-simulation-marketing-technology-2026)
- [New Market Pitch — AI market research funding tracker](https://newmarketpitch.com/blogs/news/ai-powered-market-research-list-deals)
- [Vault — EY and Aaru synthetic consumers](https://vault.com/blogs/consult-this-consulting-careers-news-and-views/why-ey-is-experimenting-with-ai-synthetic-consumers-for-strategy-work)
- [SYMAR](https://www.symar.ai/)
- [SiliconANGLE — Artificial Societies](https://siliconangle.com/2025/07/30/ai-startup-artificial-societies-simulates-behavior-target-audiences-speed-market-research/)
- [AI Market Watch — DoppelIQ](https://www.ai-market-watch.com/company/doppeliq)
