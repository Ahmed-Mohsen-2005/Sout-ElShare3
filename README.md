# Sout El Share3 (صوت الشارع) — hackathon demo

Test a price on synthetic Egyptians **built from published Egyptian survey data**, watch word of mouth spread,
and compare two prices on the same population.

**Generic:** any product or service, any of Egypt's 27 governorates or all Egypt (population-weighted), urban / rural / both,
any sample size (default 50, cap `SES_MAX_AGENTS`, default 1000), price per purchase, per month or one-time.
Each run pulls the numbers that apply to it (that governorate's census population and urban share, the HIECS spending of its
region, the budget share and CPI inflator of the product's category) and lists them with sources on the **Data** tab.

The cached reference run (`?demo=1`) is a grocery delivery app in Dakahlia, 10 vs 5 EGP per order, 50 agents.

Team plan: [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) · Blueprint: [docs/product/implementation-blueprint.md](docs/product/implementation-blueprint.md) · Rules for Claude sessions: [CLAUDE.md](CLAUDE.md)

## Run it (one terminal, from the repo root)

```bash
pip install -r requirements.txt
uvicorn services.api.app.main:app --port 8000      # or ./run.sh, run.bat on Windows
python -m pytest -q                                 # tests
```

Open http://localhost:8000 after building the web app once (`cd apps/web && npm ci && npm run build`, Node 20). Without Node, use
`docker compose up` (web on :8080, API on :8000) or the hosted Vercel deployment (`infrastructure/VERCEL.md`). The API runs
without the build.

- `http://localhost:8000/?run=<id>` reopens any saved run (ids from `/api/runs`).
- `http://localhost:8000/?run=demo` opens the cached reference run straight away (use this for the video if the network is bad).
- Pages: Overview, Research Studio, Live Run, Population Explorer, Simulation Lab, Social Network Explorer, Scenario Lab
  (with Parallel Egypt), Business Intelligence, Decision Review (council, next test), Creative Studio, Decision Reports,
  Trust & Validation, Settings. Every agent fact and number shows its source and status.

### Live LLM agents (recommended for the video)

Without credentials the app uses the transparent **rules engine** (no API calls). To make every consumer agent a Claude call:

```bash
ant auth login                 # or: export ANTHROPIC_API_KEY=...   (Windows: set ANTHROPIC_API_KEY=...)
uvicorn services.api.app.main:app --port 8000    # header shows "Live LLM agents"
python -m scripts.make_demo --engine llm   # optional: re-cache the reference run with LLM agents (~300 calls)
```

`SES_MODEL` (default `claude-haiku-5-5`, the low-cost crowd model) and `SES_CONCURRENCY` (default 8) are optional.
A Claude Pro subscription does not include API access; the API needs a Console account. 300 Haiku calls cost cents.
If every LLM call fails, the run stops with the error instead of silently pretending; partial failures are shown in the UI.

### Frontend development

```bash
cd apps/web && npm ci && npm run dev      # Next.js on :3000, calls the API on :8000
npm run build                            # writes apps/web/out, served by FastAPI
```

## How a persona is built (and why it is explainable)

Every agent carries a `facts` list; each fact is tagged **published**, **derived**, or **assumption** with its source.

| Step | Data | Status |
|---|---|---|
| Governorate, urban/rural | Census 2017 population (for all-Egypt sampling) and urban share of the chosen governorate | published |
| Region stratum | HIECS 2021/22 per-capita spending: metropolitan 2,658; Lower urban 2,084 / rural 1,735; Upper urban 1,974 / rural 1,551; frontier 1,415 EGP/month | published |
| Household spending | Lognormal around the regional mean; spread from HIECS median/mean (5,733 / 6,517) | derived |
| Spending quintile | Position in the national HIECS per-capita distribution (mean 1,931) | derived |
| Food share | Engel curve held at HIECS 39.3% national | derived |
| Budget for the product's category | Share of household spending (food 39.3% published; housing, health, transport from CPI weights; others assumed) x category CPI inflator | derived / assumption, per category |
| 2026 prices | CAPMAS CPI FY21/22 to FY25/26 (food 116.3 to 312.1; overall 121.0 to 276.6) + Oct-2026 inflation 12.7% | derived |
| Food insecurity | Arab Barometer VII Egypt: 68% ran out of food before having money (women 71%, men 65%) | published margin, assumed gradient |
| Women's work | Arab Barometer VII: 72% housewives, 15% employed | published |
| Internet / news | Arab Barometer IX (2025): 32% offline; TV 45%, social 43% | published margin, assumed gradient |
| Household size shape, age, place names | modelling choices, means held to published targets | assumption |

**Calibrated sample selection:** 50 agents are noisy, so the persona agent draws 25 candidate samples and keeps the one
closest to the published targets. The Population tab shows the remaining gaps.

**The LLM is constrained to the facts.** The system prompt forbids inventing income, family, job or place, and the agent
sees only its fact sheet plus the offer. Output is strict JSON (`decision, intent, wtp_egp, reason, objection, shares_with_friends, influenced_by`).

## Word of mouth and herding control

Agents sit in a small social network (ties weighted to the same area, similar age and income). Each round an agent hears
friends who share, and may update. LLM agent populations tend to converge, so every update passes through
**Friedkin-Johnsen anchoring** (λ = 0.4 toward the agent's own first, data-grounded reaction) and a **max 1-point move per round**.
The Word-of-mouth tab reports opinion spread per round and flags herding if spread falls by more than 35%.
Messages that carry no information about the offer (an offline neighbour saying "I don't use apps") do not influence others.

## Rules engine (fallback)

A utility model over persona facts: fit of the offer for this household (category and channel: children for education, age for health, internet and urban for online/delivery, ...)
minus price pain scaled by price sensitivity (food insecurity, low quintile): the monthly cost against that household's budget for the category
(one-time prices against about three months of household spending) and the gap to what people pay today, if given. Coefficients are **our assumptions**, labelled as such in the UI.
It exists so the demo always runs; the LLM engine is the product.

## API

`POST /api/study` with JSON: `product, category, governorate, area, price_a, price_b, unit, purchases_per_month, channel,
reference_price, n, rounds, engine, seed` (all optional; `GET /api/meta` lists governorate and category keys).
`POST /api/brief` turns free text (Arabic or English) into those fields (Claude if credentials exist, simple rules otherwise).

## Data sources

- CAPMAS HIECS 2021/22 (ERF Harmonized), as published in UNU-WIDER EGYMOD v1.0 Country Report: https://www.wider.unu.edu/sites/default/files/Publications/Report/PDF/CR-EGYMOD-v1.0.pdf
- Arab Barometer Wave VII Food Insecurity Report: https://www.arabbarometer.org/wp-content/uploads/ABVII_Food_Insecurity_Report-ENG.pdf
- Arab Barometer Wave IX Egypt report: https://www.arabbarometer.org/wp-content/uploads/Arab-Barometer-Wave-9-Egypt-Public-Opinion-Report-En-.pdf
- CAPMAS Census 2017 by governorate (via Wikipedia 'Demographics of Egypt'): https://en.wikipedia.org/wiki/Demographics_of_Egypt
- CBE CPI press release, October 2026: https://www.cbe.org.eg/en/news-publications/news/2026/11/09/08/58/cpi-press-release-october-2026

## Live vs planned

- **Live:** data-grounded personas with provenance, first reaction, word-of-mouth rounds over a social graph, herding control,
  A/B price test on the same population, segments, objections, quotes, recommendations, SQLite run history (`/api/runs`), cached fallback run.
- **Planned for the final:** HIECS microdata sampling (ERF registration), hold-out Arab Barometer benchmark (trust score),
  an Egypt map, LLM analyst for recommendations, run comparison view.

## Layout

```
services/api/app/main.py        FastAPI app (API + serves the built UI)
services/population/            data_sources.py (loads data/processed, per-run provenance), personas.py (Persona agent)
services/simulation/simulate.py Simulator + consumer agents + herding control
services/analytics/analysis.py  Analyst (segments, price curve, recommendations)
data/processed/                 governorates, hiecs, cpi, arab_barometer, categories (edit to update data)
apps/web/                       Next.js web app (src/; build output apps/web/out)
scripts/make_demo.py            caches the reference run
tests/                          end-to-end tests
docs/                           blueprint, proposal, implementation plan
```
