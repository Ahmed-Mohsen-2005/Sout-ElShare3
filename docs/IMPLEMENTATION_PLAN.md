# Sout El Share3: distributed implementation plan (4 members, 4 Claude accounts)

Source of truth for scope: [`docs/product/implementation-blueprint.md`](product/implementation-blueprint.md) (the "blueprint").
Every feature in the blueprint is assigned below to one owner, one priority and one sprint. Section 9 is a
traceability matrix from every blueprint section to task IDs; if a blueprint line has no task ID, that is a bug in this plan.

Plan date: 10 Dec 2026. Hackathon dates: application 10 Dec, qualifiers announced 18 Dec, final 28-29 Dec (Cairo).

---

## 1. Priorities

| Priority | Meaning | Deadline |
|---|---|---|
| **P0** | Needed for the hackathon final: blueprint section 21 must-haves, plus everything a P0 item depends on | 26 Dec (code freeze 27 Dec) |
| **P1** | Blueprint "high-priority differentiators" and Phase 4 items that can make the final if P0 is done | 26 Dec, best effort |
| **P2** | Production MVP and startup scope (blueprint sections 16, 18, 19, 25 "Engineering/Business", Module L) | After the final |

Rule: nobody starts a P1 task while one of their own P0 tasks is open, unless it is blocked.

---

## 2. Team and ownership

Each member works with their own Claude account. Ownership is by **folder**, so four Claude sessions can work in parallel without editing the same files.

| Member | Area | Owns these folders | Blueprint modules |
|---|---|---|---|
| **M1** (name: ______) | Platform, API, orchestration, agents, reports, infrastructure | `services/api/`, `services/orchestrator/`, `services/reporting/`, `infrastructure/`, `packages/config/`, `.github/`, `docker-compose.yml` | A (Research Studio backend), J, K, L, sections 9, 12, 14, 15, 16 |
| **M2** | Data, population, personas, trust and validation | `services/population/`, `services/trust/`, `data/`, `docs/data-governance/`, `docs/methodology/` | B, C, H, sections 11, 17.3 |
| **M3** | Simulation, social influence, scenarios, analytics, business intelligence | `services/simulation/`, `services/analytics/` | D, E, F, G, I, Decision Evidence Graph data, section 10 |
| **M4** | Web application, UX, demo | `apps/web/`, `apps/web-vite/` (until retired), `packages/design-system/`, `packages/api-client/`, `packages/shared-types/` (generated) | Section 8 (all screens), Control Room, demo narrative (21) |

Business tasks (section 8 of this plan) are shared; each has a named owner.

**Shared files** (`services/api/app/schemas/`, `docs/IMPLEMENTATION_PLAN.md`, `CLAUDE.md`, `requirements.txt`, root `README.md`): change only through a PR that tags all four members.

---

## 3. How the four Claude accounts work in parallel

1. **Read first.** Every Claude session reads `CLAUDE.md`, this plan, and the blueprint sections named in its task before writing code.
2. **One task, one branch, one PR.** Branch name `m<N>/<task-id>-<slug>`, for example `m3/M3-05-social-engine`. Keep PRs under about 600 changed lines; split bigger tasks.
3. **Contracts first.** Day 1-2 (11-12 Dec) M1 publishes the shared Pydantic schemas (task M1-02) and the OpenAPI spec. Everyone codes against them. M4 starts on mocks generated from the same schemas, so frontend never waits for backend.
4. **Main is always green.** CI runs `pytest` and the web build on every PR. No merge with a red check. Do not skip or delete a test to get green.
5. **Review.** Each PR is reviewed by one other member (rotation: M1 reviews M2, M2 reviews M3, M3 reviews M4, M4 reviews M1). Schema changes need all four.
6. **Rebase daily.** `git pull --rebase origin main` before starting work each day, and before opening a PR.
7. **Daily sync, 9 PM Cairo, 15 minutes.** Each member says what merged, what is next, and what blocks them. Update the status column in section 7.
8. **No secrets or restricted data in git.** API keys go in `.env` (see `.env.example`). Survey microdata goes in `data/raw/` (gitignored).
9. **Provenance is mandatory.** Any new number shown to a user is labelled published, derived or assumption, with its source (blueprint principle 1).
10. **Integration checkpoints** (section 6): everything merged by the checkpoint date must run end-to-end from the UI.

Claude cost tip: consumer agents use `claude-haiku-5-5`; brief, study design and report use `claude-opus-5-5`. Develop and test on the rules engine (`SES_ENGINE=rules`), and run LLM mode only for integration tests and the demo.

---

## 4. Target architecture (blueprint 12, 13)

Already done on 10 Dec: current working app moved into the blueprint's monorepo layout.

```text
apps/
  web/                  M4  Next.js app (new, replaces web-vite)
  web-vite/             M4  current working React UI, served by the API until web reaches parity
services/
  api/app/main.py       M1  FastAPI (legacy /api/* today; /api/v1/* to build)
  api/app/schemas/      M1  shared Pydantic contracts (create in M1-02)
  orchestrator/         M1  study pipeline / LangGraph
  reporting/            M1  decision report + exports
  population/           M2  data_sources.py, personas.py (today); ingestion/, sampling/, personas/ (to build)
  trust/                M2  benchmarks/, calibration/, audits/
  simulation/           M3  simulate.py (today); behavior/, consumers/, social/, scenarios/, creative/
  analytics/            M3  analysis.py (today); segments/, pricing/, clustering/, business/, evidence/
packages/               M4  shared-types (generated), api-client, design-system; M1 config
data/processed/         M2  versioned JSON the engine reads (published aggregates today)
data/raw/               M2  restricted microdata, gitignored
data/synthetic-fixtures/ M4/M3 fixtures for mocks and tests
docs/                   all product/, architecture/, methodology/, data-governance/, decisions/
infrastructure/         M1  docker/, migrations/, deployment/
scripts/                     make_demo.py
tests/                       end-to-end tests (per-service tests live in each service's tests/)
```

Stack decisions (blueprint 12):

| Layer | Hackathon (P0) | Production (P2) |
|---|---|---|
| Frontend | Next.js, TypeScript, Tailwind, shadcn/ui, Framer Motion, Recharts, React Flow, TanStack Query, MapLibre (or SVG map if licensing blocks) | same |
| API | FastAPI + Pydantic, versioned `/api/v1` | same |
| Database | SQLAlchemy + Alembic; PostgreSQL in docker-compose, SQLite fallback for a laptop demo | PostgreSQL with backups |
| Jobs | In-process async runner with SSE progress | Redis + Celery workers (or Temporal) |
| Orchestration | Plain-Python pipeline with LangGraph-shaped nodes | LangGraph (P1 port) |
| Analytics | pandas, NumPy, scikit-learn, NetworkX, sentence-transformers | same |
| LLM | Provider abstraction; Claude default | same, plus others behind the abstraction |
| Infra | Docker, docker-compose, GitHub Actions CI, one hosted demo instance | staging/production separation, tracing, error monitoring, secrets manager |

Do not add a framework without a concrete need (blueprint 9.2). Streamlit is not used for the product UI (8.1).

---

## 5. Tasks by member

Columns: ID, priority, task, acceptance criteria (done when), blueprint reference, depends on.

### M1: Platform, API, orchestration, agents, reports, infrastructure

| ID | P | Task | Done when | Blueprint | Depends |
|---|---|---|---|---|---|
| M1-01 | P0 | Docker: Dockerfiles for api and web, `docker-compose.yml` (api, postgres, redis, web) | `docker compose up` serves the app | 12.4, 13 | - |
| M1-02 | P0 | Shared schemas v1 (Pydantic) for all entities: Organization, User, Study, AudienceDefinition, Persona, Scenario, SimulationRun, AgentReaction (9.4 shape), SocialEdge, OpinionState, AnalysisResult, Benchmark, ValidationResult, Report, AuditEvent. Generate OpenAPI + TS types into `packages/shared-types` | Merged by 12 Dec; M2, M3, M4 approve | 9.3, 9.4, 14.1 | - |
| M1-03 | P0 | Database layer: SQLAlchemy models + Alembic migrations for M1-02 entities; versioning fields (dataset, sampling method, persona schema, behavioral model, social model, LLM model id, prompt template, scenario version, seed, analysis code version) | A run can be reloaded and replayed from its stored versions and seed | 14.1, 14.2, principle 5 | M1-02 |
| M1-04 | P0 | API v1, all endpoint groups: studies CRUD; design; approve; audience; population coverage/preview; personas; scenarios; runs; cancel; events; summary/segments/pricing/objections/social/evidence; trust overview/benchmarks/evaluations; reports create/get/download. Keep legacy `/api/*` until web-vite retires | OpenAPI documents every endpoint; schema-validated; tests per group | 15.1 | M1-02 |
| M1-05 | P0 | Run lifecycle: async execution, statuses, cancel, safe retry, failure inspection, progress events streamed with SSE per agent and per round | UI shows live progress; a failed run shows its error and can be retried | 8.6, 12.2, 17.2, 25 | M1-04 |
| M1-06 | P0 | Pause / resume / step / replay of a run (control room) | Control room buttons work on a live run and on a stored run | 8.6, 8.13 | M1-05, M3-06 |
| M1-07 | P0 | Orchestrator pipeline (nodes: brief, study design, user approval, population sampling, persona construction, individual simulation, social rounds, scenario comparison, statistical analysis, trust checks, decision report) with an explicit state object; Orchestrator Agent coordinates services | Pipeline runs end-to-end and stops at the approval gate | 6, 9.1, 9.2 | M1-04 |
| M1-08 | P0 | Brief Agent v2: extracts study fields (study name, business problem, product/service, category, current proposition, target market, target audience, geographic scope, primary decision, alternatives, competitors, price range, success metric, constraints, evidence required, risk level); Egyptian Arabic, English, Franco-Arabic; missing-information and contradiction detection | Extracted fields editable; missing critical info requested before run | 7.1, 9.1 | M1-02 |
| M1-09 | P0 | Study Designer Agent: research questions, hypotheses (labelled "proposed hypothesis"), scenario and variable generation, proposed sample size with rationale, study complexity and cost/compute estimate, simulation plan preview; human approval before execution | User approves or edits the plan before anything runs | 7.1, 9.1 | M1-08 |
| M1-10 | P0 | LLM provider abstraction; model and prompt-template version registry; logging of latency, tokens, cost and failure rate per call, per run, per study, per 100 personas, per scenario | Every run stores its cost metadata; cost shown in Simulation Lab | 10.4, 18.3, rules 13-14 | - |
| M1-11 | P0 | Report Agent + decision report builder from structured outputs only: 15 sections (executive summary, business decision, study setup, audience, data provenance, methodology, results, segments, price/scenario analysis, objections and motivations, social simulation, recommendations, confidence and limitations, proposed real-world validation, technical appendix) + decision memo items; states outputs are simulated | Every number in the report traces to a stored result (checked by M2-12) | 7.7, 8.12, 9.1 | M3-07, M2-11 |
| M1-12 | P0 | PDF export of the report | Download works from Decision Reports | 7.12, 8.12 | M1-11 |
| M1-13 | P1 | PPTX and Excel exports | Downloads open in PowerPoint / Excel | 7.12 | M1-12 |
| M1-14 | P1 | Adversarial Consumer Council: analytical lenses (price, quality, trust, convenience skeptic; competitor advocate; low-awareness consumer; household budget critic), labelled as lenses, not segments; outputs strongest objections, failure conditions, contradictory evidence, unanswered questions, disproving experiments | Council panel in report and UI | 7.10 | M3-07 |
| M1-15 | P1 | Autonomous Experiment Optimizer (transparent heuristic): review uncertainty, find high-impact assumptions, generate candidate experiments, rank by expected uncertainty reduction, recommend next scenario, ask approval | "Next test" card with reasoning; runs only after approval | 7.11 | M3-07, M2-11 |
| M1-16 | P1 | LangGraph port of the orchestrator | Same tests pass on the graph version | 9.2, 12.3 | M1-07 |
| M1-17 | P1 | Responsible-use guardrails: screen briefs for political persuasion, discriminatory targeting, impersonation, sensitive categories (fintech, health claims); human-review flag; all synthetic reactions labelled | Blocked/flagged briefs show why | principle 10, 16.3 | M1-08 |
| M1-18 | P0 | CI (pytest, web build, lint) and one hosted demo instance for the demo link | Link works from any browser | 12.4 | M1-01 |
| M1-19 | P1 | Security baseline for the demo: input validation, rate limits, secure upload handling (creatives), secrets from env | Upload of an image is size/type checked | 16.1 | M1-04 |
| M1-20 | P2 | Auth and workspace: session auth, `/me`, organizations, workspaces, roles and permissions (RBAC), organization data isolation, audit log events, study history, saved audiences/persona templates, scenario versioning UI hooks | Isolation integration test passes | 7.12, 14.1, 15.1, 16.1, 25 | M1-03 |
| M1-21 | P2 | Collaboration: comments, shared reports, API access tier, usage metering and billing, SSO (enterprise) | - | 7.12, 18 | M1-20 |
| M1-22 | P2 | Production operations: structured logs, error monitoring, distributed tracing, encrypted storage, TLS, backups with restore tests, dependency and container scanning, environment separation (local, staging, production), object storage for uploads and reports | Release gates of 17.5 checked | 12.4, 16.1, 17.5, 25 | M1-18 |
| M1-23 | P2 | Privacy workflows: retention periods, deletion workflow, abuse reporting, organization-level controls | - | 16.2, 16.3 | M1-20 |

### M2: Data, population, personas, trust and validation

| ID | P | Task | Done when | Blueprint | Depends |
|---|---|---|---|---|---|
| M2-01 | P0 | Data registry `data/registry.yaml`: per source name, publisher, country, wave/year, access date, licence and terms (ERF HIECS is non-commercial), checksum, variable list, sampling design, weight variables, known limitations, processing version, approval status; exposed via `/population/coverage` | Trust Center lists every source with vintage | 11.2, 8.11 | - |
| M2-02 | P0 | Data access: apply for HIECS 2021/22 microdata (ERF) and download Arab Barometer Wave VII Egypt microdata; record terms; inspect codebooks; write data dictionary | Files in `data/raw/` (gitignored); dictionary in `docs/methodology/` | 7.2, 11.1, 20 Phase 0, 27 Q3-Q4 | - |
| M2-03 | P0 | Ingestion pipeline: raw → schema/type validation → missingness and weights inspection → cleaning → derived variables with formulas → validation against published tables → versioned processed dataset | Rerunning the pipeline reproduces the same checksum | 11.1 | M2-02 |
| M2-04 | P0 | Weighted sampling engine: survey weights, joint distributions preserved (draw whole households/respondents, not independent attributes), no implausible households, missingness and imputation recorded, reproducible seed; current aggregate-based calibrated sampler kept as labelled fallback | Unit tests: weight normalisation, sampling constraints; sample matches weighted targets | 7.2, 17.1, 25 | M2-03 |
| M2-05 | P0 | Audience filters where the source supports them: governorate, urban/rural, age group, income/expenditure band, household size and composition, employment/occupation, education, asset or purchasing-power proxy; coverage warning when a filter leaves too few source records (never imply governorate precision the survey cannot support) | Filters change the sample; low-coverage warnings shown | 7.2, 8.5 | M2-04 |
| M2-06 | P0 | Persona engine v2: synthetic ID and name only; household, demographic, economic attributes; survey-grounded attitudes; language and tone settings; provenance per field; observed vs derived vs LLM-generated wording kept separate; confidence and missing-data flags; no sensitive traits from weak proxies | Every persona field has provenance or an explicit uncertain label | 7.2, 9.1 (Persona Agent), 11.3 | M2-04, M1-02 |
| M2-07 | P0 | Persona state and memory: category familiarity, brand familiarity, price sensitivity, trust propensity, convenience preference, quality/value priorities, awareness, sentiment, interest, intent, objections, exposure history, social links, memory of simulated interactions; each with estimation method; stable facts immutable; every state change records why; replay from saved initial state | Persona consistency test passes across rounds | 7.3 | M2-06 |
| M2-08 | P0 | Population preview and save audience: composition, weighted vs unweighted counts, distributions, source vintage, persona preview, compare two audience definitions | Endpoint backs Population Explorer | 7.2, 8.5, 15.1 | M2-05 |
| M2-09 | P0 | Benchmark suite: choose 20-30 held-out Arab Barometer questions (at least 10 for the final) not used in persona construction; store observed weighted distributions overall and by subgroup; benchmark split recorded | Hold-out list in `docs/methodology/benchmarks.md` | 7.8, 27 Q5 | M2-02 |
| M2-10 | P0 | Evaluation runner: simulated vs observed aggregate distributions; metrics chosen by question type (MAE for proportions, Brier for binary, log loss for categorical, distribution distance, calibration curves, subgroup error gaps, diversity/collapse, repeat-run stability, persona consistency); stores ValidationResult with model and dataset versions | `/trust/evaluations` returns real numbers, none invented | 7.8, 17.3, 22 | M2-09, M3-02 |
| M2-11 | P0 | Confidence label rubric (higher / moderate / low evidence) documented and computed per question, segment and recommendation; feeds report and UI | Rubric in `docs/methodology/confidence.md`; labels never hard-coded | 7.8 | M2-10 |
| M2-12 | P0 | Trust Agent: checks provenance, uncertainty, unsupported claims and validation status; verifies generated text and report claims against structured results (unsupported-claim rate) | Report fails the check if a claim has no stored source | 9.1, 17.3, 25 | M1-11 |
| M2-13 | P0 | Trust dashboard backend: dataset coverage, source vintage, benchmark results, calibration status, subgroup performance, confidence, missingness, assumptions, model version, run reproducibility, known limitations | `/trust/overview` backs the Trust Center | 7.8, 8.11 | M2-10 |
| M2-14 | P1 | CPI vintage handling: document index and base period, apply only to monetary fields, keep original values, store adjusted values separately, state that inflation does not update behaviour | Persona shows both 2021/22 and adjusted values | 11.4 | M2-06 |
| M2-15 | P1 | Sensitivity tests: to sampling changes and to prompt changes; calibration procedure documented | Results shown in Trust Center | 7.8, 17.3 | M2-10 |
| M2-16 | P1 | Methodology docs: sampling, persona construction, behavioural assumptions, limitations; data-governance docs | `docs/methodology/`, `docs/data-governance/` filled | 13, 20 Phase 0 | - |
| M2-17 | P1 | Bias audit of personas (stereotyping by region, gender, class) and Egyptian Arabic naturalness review | Findings documented and fixed | 17.4, 23, principle 6 | M2-06 |
| M2-18 | P2 | Human validation loop: approved recruitment process, record question/sample/date/method, compare real vs simulated, calibrate on training/validation only, separate final test set, report weak areas | First real comparison stored | 7.8, 5.3 point 8 | M2-10 |
| M2-19 | P2 | Data safety: access control on raw data, no respondent identifiers, synthetic IDs separate from source IDs, export audit, re-identification safeguards, legal review before commercial use (HIECS licence conflict) | Checklist signed off | 11.3, 16.2, 25 | M2-03 |

### M3: Simulation, social influence, scenarios, analytics, business intelligence

| ID | P | Task | Done when | Blueprint | Depends |
|---|---|---|---|---|---|
| M3-01 | P0 | Structured reaction per agent per round (9.4): interest score, stated purchase intent, perceived value, WTP {value, currency, confidence, method, evidence, calibration status}, perceived quality, trust, comprehension, brand preference, switching likelihood, retention intention, barriers/objections[], motivations[], information needs, reasoning summary (separate field), evidence status, uncertainty flags | Stored as AgentReaction + OpinionState | 7.4, 9.4, 10.2 | M1-02 |
| M3-02 | P0 | Hybrid behavioural model: numbers from a transparent score model with documented coefficients (current rules engine generalised); Claude only writes reasons, objections and Egyptian Arabic wording constrained by the computed numbers (layer 6 explanation); batching, caching of persona context, small model for routine text | LLM cannot change a computed number; mismatch check passes | 7.4, 10.1, 10.2, 10.4, principle 8 | M3-01 |
| M3-03 | P0 | Separate measures everywhere: interest, stated intent, modelled conversion (with stated assumptions), actual purchases (client data only, empty until provided) | Report and UI show four labelled measures | principle 3, 7.4, 23 | M3-02 |
| M3-04 | P0 | Scenario engine: baseline + N alternatives; scenario types price increase/decrease, discount/promotion, bundle/pack size, product feature, quality claim, packaging, brand name, slogan, advertisement, delivery fee, delivery speed, return policy, distribution channel, competitor entry, economic/supply shock, positioning; changed variables explicit; same sample; common seeds; non-tested variables fixed; repeated runs with mean, spread, stability; scenario versions saved | 3+ scenarios compared on one population | 7.4, 8.8, 10.3, 14.1 | M3-02 |
| M3-05 | P0 | Social engine v2: graph with relationship types (household, friend/acquaintance, community, interest-based, influence) and weights; homophily; exposure probability; message valence; repeated exposure; trust in source; susceptibility/resistance; household influence; prior attitude; explicit, testable update equations; herding control kept; 3 rounds default; graph labelled as modelled | Unit tests for update rules; LLM never replaces the dynamics | 7.5, 9.1, rule 7 | M3-01 |
| M3-06 | P0 | Social outputs: initial vs final sentiment, opinion-change rate, positive/negative word of mouth, propagation paths, influential nodes (centrality), community differences, polarization/disagreement, stable vs unstable opinions, per-round replay data, SocialEdge and OpinionState records | `/runs/{id}/social` backs the Social Explorer | 7.5, 8.7 | M3-05 |
| M3-07 | P0 | Analytics: segment adoption, price acceptance curve and price sweep, price sensitivity, WTP distribution, objection and motivation clusters (sentence-transformers + K-means), brand preference, scenario comparison and ranking, geographic and income/household comparisons where supported, sensitivity analysis, stability across repeated runs; every metric stored as AnalysisResult with uncertainty (bootstrap interval) and method | Every chart value has an interval | 7.7, 12.3, 20 Phase 2 | M3-04 |
| M3-08 | P0 | Business calculations with explicit assumptions (unit cost, variable costs, fixed costs, price, reachable audience, distribution, conversion, repeat purchase, time horizon, currency and tax): revenue scenarios, contribution margin, break-even, segment opportunity, price/volume trade-off, launch-readiness checklist, scenario ranking | Formulas unit-tested; outputs say they are not market forecasts | 7.7, 17.1 | M3-07 |
| M3-09 | P0 | Decision Evidence Graph data: every recommendation links business question, scenario, population definition, sources and versions, contributing personas/segments, reactions and reasons, social changes, model outputs, run stability, validation evidence, assumptions and uncertainty | `/runs/{id}/evidence` returns a graph | 5.4, 15.1 | M3-07, M2-11 |
| M3-10 | P0 | Unit tests: behavioural functions, social update rules, metric calculations, financial formulas, scenario variable validation | Coverage of every function above | 17.1 | ongoing |
| M3-11 | P1 | Creative and Advertising Intelligence: inputs ad text, slogan, brand name, product description, packaging image, ad image (Claude vision), multiple alternatives; dimensions clarity, comprehension, relevance, credibility, emotional appeal, differentiation, memorability proxy (labelled as proxy), purchase motivation, objections, cultural/language ambiguity, audience-message fit, message fatigue; outputs comparison, segment reaction, confusing phrases, positive/negative interpretations, copy suggestions, reasons, confidence and limitations | Two ads compared on one population | 7.6, 8.9 | M3-04 |
| M3-12 | P1 | Parallel Egypt / alternate futures: baseline, higher price pressure, lower purchasing power, competitor promotion, better delivery availability, different positioning; same sample, explicit changed assumptions, separated from observed data, differences and sensitivity, labelled "hypothetical, not a forecast" | Scenario Lab shows a futures comparison | 7.9 | M3-04 |
| M3-13 | P2 | Video concept/storyboard input for creative tests | - | 7.6 | M3-11 |
| M3-14 | P2 | Fit response curves to real experimental data when pilot data exists | - | 10.2 | M2-18 |

### M4: Web application, UX, demo

| ID | P | Task | Done when | Blueprint | Depends |
|---|---|---|---|---|---|
| M4-01 | P0 | Next.js app in `apps/web`: TypeScript, Tailwind, shadcn/ui, Framer Motion, Recharts, React Flow, TanStack Query, react-hook-form + zod; Arabic (RTL) and English; navigation: Overview, Research Studio, Population Explorer, Simulation Lab, Social Network Explorer, Scenario Lab, Creative Studio, Business Intelligence, Trust & Validation Center, Decision Reports, Workspace Settings | App shell deployed with all 11 nav items | 8.1, 8.2 | - |
| M4-02 | P0 | `packages/api-client` generated from OpenAPI; mock API from `data/synthetic-fixtures` so screens can be built before the backend | Screens run on mocks and on the real API by env flag | 15.1 | M1-02 |
| M4-03 | P0 | Research Studio: brief editor, extracted fields (editable), audience builder, hypothesis list, scenario matrix, missing-information panel, sample plan, cost/compute estimate, approve and run | A non-researcher can create and approve a study | 7.1, 8.4 | M4-02 |
| M4-04 | P0 | Population Explorer: Egypt map (MapLibre, or SVG if map licensing blocks) or geographic breakdown, segment filters, demographic and household distributions, weighted vs unweighted counts, composition, source and vintage, persona preview with provenance badges, save audience, compare two audiences, precision warnings | Matches M2-08 data | 7.2, 8.5 | M2-08 |
| M4-05 | P0 | Simulation Lab and Live Simulation Control Room: objective, sample, settings, scenario selection, progress, live metrics (interest, intent, price acceptance), agent activity feed in Egyptian Arabic, current round, top objections, influential nodes, pause/resume/step/replay, logs and errors, cost; clear "simulated" labels | Demo runs live with SSE | 8.6, 8.13 | M1-05, M1-06 |
| M4-06 | P0 | Social Network Explorer: interactive graph, community filters, influence strength, agent detail panel, round selector, initial vs final opinion, propagation path, replay | Clicking an agent shows who influenced whom | 7.5, 8.7 | M3-06 |
| M4-07 | P0 | Scenario Lab: baseline, alternatives, variables changed, side-by-side results, sensitivity charts, assumption comparison, save scenario version | 3+ scenarios side by side | 8.8 | M3-04 |
| M4-08 | P0 | Business Intelligence: executive KPI cards, segment comparison, price response chart, WTP distribution, objection and motivation clusters, scenario ranking, financial model with editable assumptions, recommended next steps | Editing unit cost updates break-even | 7.7, 8.10 | M3-07, M3-08 |
| M4-09 | P0 | Trust & Validation Center: dataset registry, benchmark suite, performance metrics, calibration status, subgroup analysis, confidence explanation, model and prompt versions, reproducibility metadata, known limitations | Shows M2-13 data | 7.8, 8.11 | M2-13 |
| M4-10 | P0 | Decision Reports: report viewer (15 sections) and download; Decision Evidence Graph view (React Flow) opened from every recommendation | "Why this recommendation?" opens its graph | 5.4, 8.12 | M1-11, M3-09 |
| M4-11 | P0 | Demo: cached fallback run in the new UI, demo script following the section 21 narrative, retire `apps/web-vite` once parity is reached (target 24 Dec) | Full demo rehearsed twice | 21 | all P0 |
| M4-12 | P1 | Overview dashboard: recent studies, status, runs completed, saved audiences, latest reports, usage and plan, validation notices, quick start | - | 8.3 | M1-04 |
| M4-13 | P1 | Creative Studio: upload or enter creatives, alternatives, audience, evaluation dimensions, preview extracted text/image observations, run, compare, objections and suggested edits | - | 8.9 | M3-11 |
| M4-14 | P1 | Council and Optimizer panels; Parallel Egypt view in Scenario Lab | - | 7.9-7.11 | M1-14, M1-15, M3-12 |
| M4-15 | P1 | Workspace Settings screen (models, data sources, API key status) | - | 8.2 | M1-04 |
| M4-16 | P2 | Collaboration UI (comments, sharing), exports UI, accessibility audit, usage and billing pages | - | 7.12, 18 | M1-20, M1-21 |

---

## 6. Timeline and integration checkpoints

| Dates | Sprint | Goal | Checkpoint (must run end-to-end) |
|---|---|---|---|
| 10 Dec | Sprint 0 | Submit application with the current app; repo set up | Done: current app in repo, tests pass |
| 11-12 Dec | Contracts | M1-02 schemas + OpenAPI; M4 shell on mocks; M2 data access requests; M3 reaction schema | **12 Dec:** schemas merged, all four approve |
| 13-17 Dec | Sprint 1 (core) | M1-03..05, M1-07, M1-08, M1-10; M2-01..06, M2-09; M3-01, M3-02, M3-04, M3-05; M4-01..05 | **17 Dec:** brief → approval → personas → 3 scenarios → 3 social rounds → results, in the new UI on mocks + real API |
| 18 Dec | - | Qualifiers announced | Re-plan if final requirements are published |
| 18-23 Dec | Sprint 2 (evidence) | M1-06, M1-09, M1-11, M1-12, M1-18; M2-07, M2-08, M2-10..13; M3-03, M3-06..10; M4-06..10 | **23 Dec:** report with trust labels, evidence graph, control room, hosted demo link |
| 24-26 Dec | Sprint 3 (differentiators) | P1: M1-14, M1-15, M3-11, M3-12, M4-12..14, M2-14..17; retire web-vite | **26 Dec:** full demo narrative works twice in a row |
| 27 Dec | Freeze | Bug fixes only; record backup video; cached runs on every laptop | Tag `v1.0-final` |
| 28-29 Dec | Final | Present | - |
| Jan 2027+ | Production MVP | All P2 tasks; blueprint sections 18-20 and 25-26 | Blueprint section 25 checklist |

---

## 7. Status board

Update at the daily sync. Status: todo, doing, review, done, blocked.

| ID | Owner | Status | PR |
|---|---|---|---|
| M3-01 / M3-02 (behaviour model 2, transparent utility; LLM agents word reasons, never change numbers) | M3 | done | #23 |
| M3-03 (interest / stated intent / modelled conversion / actual purchases) | M3 | done | #23 |
| M3-04 (scenario engine v2: 16 scenario types, validation, paired comparison) | M3 | done | #32 |
| M3-05 (social engine: typed homophily graph, Friedkin-Johnsen anchoring) | M3 | done | #26 |
| M3-06 (social outputs for the Social Network Explorer) | M3 | done | #30 |
| M3-07 (analytics with intervals, themes, sensitivity, AnalysisResult rows) | M3 | done | #35 |
| M3-08 (business calculations with explicit assumptions) | M3 | done | #38 |
| M3-09 (Decision Evidence Graph data, linked recommendations) | M3 | done | #40 |
| M3-10 (unit tests of every M3 function family) | M3 | done (ongoing) | #48 |
| M3-11 (creative and advertising intelligence) | M3 | done | #41 |
| M3-12 (Parallel Egypt / alternate futures) | M3 | done | #43 |
| M3-13 (video concept / storyboard input) | M3 | done | #44 |
| M3-14 (fit response curves to real pilot data; waits for M2-18 data) | M3 | done (code); no pilot data yet | #46 |
| M2-01 / M2-02 / M2-03 (data registry, ingestion pipeline with weights and design effect, data dictionary) | M2 | done (microdata path tested on fixtures; waits on the ERF licence) | m2/M2-01-03-registry-ingestion |
| M2-04 / M2-05 (weighted sampling engine, audience filters, coverage warnings) | M2 | done | m2/M2-04-05-sampling-filters |
| M2-06 / M2-07 (persona engine v2, survey-grounded attitudes, immutable state, memory and replay) | M2 | done | m2/M2-06-07-persona-engine-v2 |
| M2-08 (population preview, saved audiences, audience comparison) | M2 | done | m2/M2-08-population-preview |
| M2-09 / M2-10 (Arab Barometer Wave IX hold-out, evaluation runner, metrics chosen for the data) | M2 | done: MAE 8.3 pts, 4 of 13 inside the survey MoE | m2/M2-09-13-trust-validation |
| M2-11 (confidence rubric v2, benchmark-based, with ceilings) | M2 | done, replaces v1 | m2/M2-09-13-trust-validation |
| M2-12 / M2-13 (Trust Agent claim checking, Trust Center dashboard) | M2 | done | m2/M2-09-13-trust-validation |
| M2-14 (CPI vintage handling: both vintages on every money figure) | M2 | done | m2/M2-14-19-cpi-sensitivity-bias-governance |
| M2-15 (sensitivity suite, calibration procedure) | M2 | done; ranking stable, level unstable below 400 agents | m2/M2-14-19-cpi-sensitivity-bias-governance |
| M2-16 (methodology and data-governance docs) | M2 | done | m2/M2-14-19-cpi-sensitivity-bias-governance |
| M2-17 (bias audit, Egyptian Arabic review) | M2 | done; B-05 open and owned by M3 (see docs/methodology/bias-audit.md) | m2/M2-14-19-cpi-sensitivity-bias-governance |
| M2-18 (human validation loop) | M2 | scaffolding done; no human study has been run, so no comparison is stored | m2/M2-14-19-cpi-sensitivity-bias-governance |
| M2-19 (data-safety checklist) | M2 | 9 automated items pass; 5 manual items outstanding, DS-13 legal review blocks commercial use | m2/M2-14-19-cpi-sensitivity-bias-governance |
| M1-11 / M1-12 (decision report, 15 sections, browser print to PDF; server-side PDF still open) | v1 10 Dec | doing | main |
| 3 word-of-mouth rounds by default | done 10 Dec | done | main |
| (copy task IDs from section 5 as they start) | | | |

---

## 8. Business and research tasks (non-code)

| ID | P | Task | Owner | Blueprint |
|---|---|---|---|---|
| B-01 | P0 | Pitch: positioning statement, what is not unique, defensible differentiation, Decision Evidence Graph story, honest limits ("screening tool, not a survey replacement") | M4 + team lead | 1, 2, 5, 21 |
| B-02 | P0 | Answer open decisions 1-12 and record each in `docs/decisions/` (one file per decision) | Team lead | 27 |
| B-03 | P1 | Customer discovery: 10-15 interviews across FMCG, agencies, startups; current alternative, cost, decisions that would change; show prototype and sample report; willingness to pay | Team lead + M4 | 4.2, 4.3, 26 week 1 |
| B-04 | P1 | Use cases one-pager per segment (FMCG, agencies, e-commerce, restaurants, startups, fintech with compliance note) | M3 | 3.1 |
| B-05 | P2 | Pilots: FMCG pricing, agency creative test, e-commerce promotion; success criteria tracked | Team lead | 19 |
| B-06 | P2 | Business model and packaging (Starter, Growth/Pro, Agency, Enterprise); validate prices in pilots, no invented benchmarks; cost per study and gross margin from M1-10 data | Team lead + M1 | 18 |
| B-07 | P2 | KPI dashboard: product, business, model/trust, impact KPI ("better-informed decisions enabled") | M1 + M2 | 22 |
| B-08 | P1 | Risk register with owners and mitigations; review weekly | Team lead | 23 |
| B-09 | P2 | Legal: dataset licences for commercial use (ERF HIECS non-commercial), terms of use, responsible-use policy | Team lead + M2 | 11, 16 |
| B-10 | P2 | Expansion to other Arab markets only when data and validation support it | Team lead | 2.1 |

---

## 9. Traceability: every blueprint section → tasks

| Blueprint section | Covered by |
|---|---|
| 1 Executive summary; decisions supported | B-01, M3-04, M3-07, M1-11 |
| 2.1 Vision, 2.2 Mission | B-01, B-10 |
| 2.3 Principles 1-10 | 1: M2-06, rule 9 · 2: M1-11 · 3: M3-03 · 4: M3-07, M2-11 · 5: M1-03 · 6: M2-17 · 7: M2-18 · 8: M3-02, M1-10 · 9: M3-09 · 10: M1-17 |
| 3 Business problem, 3.1 use cases | B-04, M3-04 scenario types |
| 4 Customers, beachhead, personas, discovery | B-02, B-03 |
| 5 Positioning, differentiation, Evidence Graph | B-01, M3-09, M4-10 |
| 6 Core user journey (17 steps) | M1-20 (workspace), M4-03, M1-08, M1-09, M2-04, M2-06, M3-02, M3-05, M3-04, M3-07, M2-12, M1-11, M4-07 (compare runs), M1-12/13 (export/share), M1-15 (validation experiment) |
| 7.1 Module A Research Studio | M1-08, M1-09, M4-03 |
| 7.2 Module B Population Engine | M2-01..06, M2-08, M4-04 |
| 7.3 Module C Persona and Memory | M2-07 |
| 7.4 Module D Consumer Simulation | M3-01..04 |
| 7.5 Module E Social | M3-05, M3-06, M4-06 |
| 7.6 Module F Creative | M3-11, M3-13, M4-13 |
| 7.7 Module G Business Decision Intelligence | M3-07, M3-08, M1-11, M4-08 |
| 7.8 Module H Trust and Validation | M2-09..13, M2-15, M2-18, M4-09 |
| 7.9 Module I Parallel Egypt | M3-12, M4-14 |
| 7.10 Module J Adversarial Council | M1-14, M4-14 |
| 7.11 Module K Experiment Optimizer | M1-15, M4-14 |
| 7.12 Module L Enterprise Workspace | M1-12, M1-13, M1-20, M1-21, M4-16 |
| 8.1 Frontend stack | M4-01 |
| 8.2-8.13 Screens and control room | M4-01, M4-03..M4-15 |
| 9.1 Agent roles (Orchestrator, Brief, Study Designer, Population, Persona, Consumer, Social, Analyst, Trust, Report) | M1-07, M1-08, M1-09, M2-04, M2-06, M3-02, M3-05, M3-07, M2-12, M1-11 |
| 9.2 Orchestration / LangGraph | M1-07, M1-16 |
| 9.3 Agent contracts, 9.4 structured response | M1-02, M3-01, M3-02 |
| 10.1-10.4 Simulation methodology | M3-02, M3-04, M3-14, M1-10 |
| 11.1-11.4 Data engineering and governance | M2-01..03, M2-14, M2-19 |
| 12 Technical architecture | Section 4 of this plan, M1-01, M1-16, M1-18, M1-22 |
| 13 Repository structure | Done 10 Dec; section 4 |
| 14 Data model and versioning | M1-02, M1-03 |
| 15 API design | M1-04 |
| 16 Security, privacy, responsible use | M1-17, M1-19, M1-20, M1-22, M1-23, M2-19 |
| 17.1 Unit tests | M2-04, M3-10, M3-08 |
| 17.2 Integration tests | M1-04, M1-05, M1-12, M1-20 |
| 17.3 Evaluation tests | M2-10, M2-12, M2-15 |
| 17.4 Human review | M2-17 |
| 17.5 Release gates | M1-22 |
| 18 Business model, packaging, cost drivers | B-06, M1-10 |
| 19 Pilots and success criteria | B-05 |
| 20 Roadmap phases 0-4 | Phase 0: M2-02, M2-16, B-02, B-03 · Phase 1-2: P0 tasks · Phase 3: M4 tasks · Phase 4: P1 tasks |
| 21 Hackathon MVP (flow, must-haves, differentiators, defer, narrative) | All P0 tasks; differentiators M3-11, M1-14, M3-12, M3-09; deferred items are P2; narrative M4-11 |
| 22 KPIs | B-07 |
| 23 Risks | B-08 (each mitigation maps to a task above) |
| 24 Engineering rules 1-18 | Section 3 of this plan and `CLAUDE.md` |
| 25 Definition of done | Section 10 below |
| 26 First 30 days | Sprints in section 6 |
| 27 Open decisions | B-02 |
| 28 Final strategy | Order of sprints: ground population → model consumer → simulate → influence → explain → prove reliability → business value → learn from reality |

---

## 10. Definition of done (blueprint 25) → tasks

| Item | Task | By final? |
|---|---|---|
| Create/edit study; define audience; preview sample | M1-04, M1-08, M4-03, M2-08, M4-04 | Yes |
| Baseline and alternatives; launch; monitor progress | M3-04, M1-05, M4-05 | Yes |
| Results by segment; objections and motivations; compare scenarios; decision report | M3-07, M4-07, M4-08, M1-11 | Yes |
| Data rights documented; source versions; weights; provenance; missingness; synthetic IDs; scenario assumptions saved; reproducible runs | M2-01, M2-03, M2-04, M2-06, M1-03 | Yes (weights depend on microdata access) |
| Benchmark design; hold-out separate; metrics fit questions; confidence rubric; subgroup limits; claims checked; "simulated" stated | M2-09..13 | Yes |
| Auth and isolation; async jobs; retry; logs and cost; backups; tests; no secrets; separate environments | M1-20, M1-05, M1-10, M1-22, M1-18 | Partly (auth, backups, environments after the final) |
| Customer tested; decision informed; feedback; pricing tested; next pilot | B-03, B-05, B-06 | After the final |

---

## 11. Starter prompt for each Claude account

Paste into Claude Code at the repo root, replacing `<N>`:

> You are working on Sout El Share3 as member M<N>. Read `CLAUDE.md`, `docs/IMPLEMENTATION_PLAN.md` and the blueprint sections listed in your tasks. Work only inside the folders M<N> owns (plan section 2). Take the next open P0 task of M<N> whose dependencies are merged, create branch `m<N>/<task-id>-<slug>`, implement it with tests, run `python -m pytest -q`, and open a PR using the template. If you need a change in another member's folder or in the shared schemas, stop and describe the change in the PR instead of making it.
