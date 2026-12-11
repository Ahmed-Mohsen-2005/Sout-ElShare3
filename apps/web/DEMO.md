# Demo script (M4-11), blueprint section 21

Target length: about 5 minutes. Everything shown is **simulated**; say so at the start and let the purple
"SIMULATED" labels do the rest.

## Setup (before recording)

```bash
# terminal 1, repo root
pip install -r requirements.txt
uvicorn services.api.app.main:app --port 8000
# terminal 2
cd apps/web && npm ci && npm run dev      # open http://localhost:3000
```

- Header badge should read **API connected**. If the API dies mid-demo, every screen except Studio and the
  report frame keeps working on the cached run (badge turns amber: "offline: cached fixture").
- Pick the **Cached demo run** in the header run picker for the walkthrough (4 scenarios, Dakahlia, n=50,
  rules engine, seed 7). Do one live run in the Studio first so the run picker has a fresh entry as backup.
- Browser zoom 90% on a 1080p screen fits the control room in one view.
- Defaults for Live Run (engine, seed, replay speed) are in **Workspace Settings**.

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
| 5 | Scenario Lab | Read across: 10 EGP baseline 4% stated intent vs 5 EGP 32% (CI 18–44%), promo 20%, phone ordering 4%. Point at "variables changed". | "Same people, same seed: only the offer changes. Interest, stated intent, modelled conversion and actual purchases stay separate; we have no purchase data and we say so." |
| 6 | Business Intelligence | Pick the 5 EGP scenario. Segment comparison → Internet. Objections: no internet / app is the biggest. Edit unit cost in the financial model and watch break-even move. | "Rural, offline households are the barrier, not just price. Money numbers are your assumptions on top of simulated intent." |
| 7 | Trust & Validation | Confidence **moderate** and its reasons; benchmark and calibration shown as missing. | "We cap confidence until a hold-out benchmark exists. No accuracy claim before it is measured." |
| 8 | Decision Reports | **Why this recommendation?** opens the evidence graph; then back to the 15-section report. | "Recommendation: shortlist the 5 EGP fee and test it with real customers, e.g. a two-week pilot with a WhatsApp ordering option for offline households." |

Optional: **Creative Studio**: keep the two sample messages, rules engine, press **Test messages**. Read the ranked cards (stated intent with its interval, interest, the nine rubric bars marked *assumption*) and the verdict: "not clear on this sample" means test both with real people. The page says so when the server does not offer message testing.

Close with the positioning line: *a screening tool to decide what to test with real customers, not a survey replacement.*

## Numbers quoted above

All from `services/api/demo_run.json` (rules engine, n=50, seed 7, 3 repeats). Re-check them on screen if the
demo run is regenerated (`python -m scripts.make_demo`).

## Rehearsal log

10 Dec 2026, rules engine, local API on :8000 and Next dev on :3000, automated walkthrough of steps 0 to 8 run twice:
both passes completed with no console errors (Live Run about 27 s from idea to report, full walkthrough about 40 s
without narration). With the API blocked, Overview, Scenario Lab, Simulation Lab and Reports showed the offline banner
and the cached run; Live Run showed the offline notice.
