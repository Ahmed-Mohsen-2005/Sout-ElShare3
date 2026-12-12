# Demo script (M4-11), blueprint section 21

Target length: about 5 minutes. Everything shown is **simulated**; say so at the start and let the purple
"SIMULATED" labels do the rest.

## Setup (before recording)

Hosted: open the Vercel link (#94). The API on free Render sleeps after ~15 minutes idle, so open the site
2 to 3 minutes early and wait for the header to read **API connected** (the "backend is waking up" banner shows
until then).

Local or offline laptop (repo root):

```bash
pip install -r requirements.txt
cd apps/web && npm ci && npm run build && cd ../..   # static site served by the API
# once #101 lands: python -m scripts.seed_demo --engine rules --if-empty
SES_ENGINE=rules uvicorn services.api.app.main:app --port 8000   # open http://localhost:8000
```

- Make the demo run first: on **Live Run** keep the sample brief, **Design the study**, **Approve and run** (rules
  engine, seed 7). Until `scripts.seed_demo` exists this is the seeded demo run; the e2e suite makes the same run.
- Pick that run (newest entry) in the header run picker for the walkthrough, not the legacy cached run: Decision
  Review and Parallel Egypt need a stored v1 run.
- Browser zoom 90% on a 1080p screen fits the control room in one view.
- Defaults for Live Run (engine, seed, replay speed) are in **Workspace Settings**.
- Before a rehearsal run `cd apps/web && npm run e2e` (about 2 minutes): it crawls all 13 screens in English and
  Arabic, desktop and phone, and drives Live Run, Decision Review, Scenario Lab, Reports and the offline fallback.

### If the API is down (fallback)

The header turns amber, **Offline · cached data**, and these screens keep working on the cached run: Overview,
Population, Simulation Lab, Network, Scenario Lab, Business Intelligence, Trust, the evidence graph in Reports.
Live Run, Research Studio, Creative Studio, Decision Review and the report frame need the API and say so.

## Story

> A grocery-delivery startup wants to launch in Dakahlia and does not know which delivery offer to lead with.
> We help them compare decisions, see why segments differ, how opinion may spread, and what to test with real
> customers next.

| # | Screen | What to do | What to say |
|---|--------|------------|-------------|
| 0 | Live Run | Keep the sample Arabic brief, press **Design the study**, read the proposed plan (scenarios, sample size and why, hypotheses marked *proposed*), press **Approve and run**. Let the pipeline stepper and the agent dots fill; open the report when "The decision report is ready" appears (about 25 s with the rules engine). | "From one sentence to a decision report: the study designer proposes, a person approves, and the run streams in live." |
| 1 | Research Studio | Show the Arabic brief, press **Extract study**, point at the filled fields, the scenario matrix and the missing-information panel. Tick approval. (Run it, or skip to the cached run.) | "A brief in plain Egyptian Arabic becomes a structured study. Nothing runs until a person approves it." |
| 2 | Population Explorer | Filter Area = Rural, open one persona, hover a provenance badge. | "Fifty synthetic households drawn from HIECS 2021/22 and Census 2017. Every fact says if it is published, derived or our assumption." |
| 3 | Simulation Lab (control room) | Baseline tab, **Start**, let round 0 fill, then **Finish round** through R3. Click an agent in the feed. | "Each dot is a simulated household reacting in Egyptian Arabic. Rounds 1 to 3 are word of mouth under an explicit, testable model." |
| 4 | Social Network Explorer | Round R3, click a node that switched, show "influenced by" and the highlighted propagation path. **Replay rounds**. | "Who influenced whom, and how opinions moved." |
| 5 | Scenario Lab | Read across: 5 EGP 23% stated intent (CI 15–31%) vs 10 EGP 12% (CI 6–19%); interest 48% vs 39%; modelled conversion 6.9% vs 3.6% (assumption). Point at "variables changed", then scroll to **Parallel Egypt** futures. | "Same people, same seed: only the offer changes. Interest, stated intent, modelled conversion and actual purchases stay separate; we have no purchase data and we say so." |
| 6 | Business Intelligence | Pick the 5 EGP scenario. Segment comparison → Internet. Objections: "مش بيستخدم نت/أبلكيشن" (no internet / app) is the biggest at 45%. Edit unit cost in the financial model and watch break-even move. | "Rural, offline households are the barrier, not just price. Money numbers are your assumptions on top of simulated intent." |
| 7 | Trust & Validation | Confidence **moderate** and its reasons; benchmark and calibration shown as missing. | "We cap confidence until a hold-out benchmark exists. No accuracy claim before it is measured." |
| 7b | Decision Review | Read two lens cards (each marked *lens, not a population segment*), then the **Next test** candidates. | "Before spending, the strongest option is argued against from the stored evidence, and the optimizer proposes the most informative next test." |
| 8 | Decision Reports | **Why this recommendation?** opens the evidence graph; then back to the 15-section report. | "Recommendation: shortlist the 5 EGP fee and test it with real customers, e.g. a two-week pilot with a WhatsApp ordering option for offline households." |

Optional: **Creative Studio**: keep the two sample messages, rules engine, press **Test messages**. Read the ranked cards (stated intent with its interval, interest, the nine rubric bars marked *assumption*) and the verdict: "not clear on this sample" means test both with real people. The page says so when the server does not offer message testing.

Close with the positioning line: *a screening tool to decide what to test with real customers, not a survey replacement.*

## Numbers quoted above

From the seeded demo run read on screen on 12 Dec 2026: sample brief, Dakahlia, n=100, rules engine, seed 7,
3 repeats, two scenarios (5 and 10 EGP delivery fee), confidence moderate. Stability across seeds: 5 EGP 22–23%,
10 EGP 9–12%. Re-read every number on screen when the demo run is re-seeded (#101) or the engine changes (#75, #96).
Note: the designer currently makes the lower price the baseline (audit P0, owned outside M4), so "5 EGP" is listed first.

## Rehearsal log

10 Dec 2026, rules engine, local API on :8000 and Next dev on :3000, automated walkthrough of steps 0 to 8 run twice:
both passes completed with no console errors (Live Run about 27 s from idea to report, full walkthrough about 40 s
without narration). With the API blocked, Overview, Scenario Lab, Simulation Lab and Reports showed the offline banner
and the cached run; Live Run showed the offline notice.

12 Dec 2026, automated pass only (`npm run e2e`, rules engine, API on :8010 with fresh databases): 113 checks passed in
1.7 minutes (52-visit crawl, mobile overflow, Live Run idea to report, Decision Review, Parallel Egypt, report frame,
offline fallback); Creative Studio test skipped until the creative comparison API is on the server (#79).
Still to do before the final: two timed human rehearsals with narration (one hosted, one offline laptop), logged here
with date, commit SHA and duration.

