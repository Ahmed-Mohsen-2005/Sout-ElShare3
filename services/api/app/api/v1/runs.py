"""Runs, progress events and run analytics (blueprint 15.1).

Runs execute synchronously on the current engine (services/simulation) and are stored as v1 rows.
Asynchronous execution with live progress is task M1-05; until then a run's events are written when it ends.
"""
import asyncio
import math
from collections import Counter

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from services.api.app import schemas as S
from services.api.app.db import dataset_version, get, list_, save
from services.api.app.db import models as M
from services.simulation.simulate import OBJECTIONS
from services.api.app.schemas.simulation import RunStatus

from . import runner
from .deps import audit, database, engine_for, llm_allowed, must_get, new_id, now, session
from .studies import latest_audience, study_scenarios

router = APIRouter(tags=["runs"])
SHARED_OFFER_FIELDS = ("product", "category", "unit", "purchases_per_month", "notes")


def _legacy_request(study, audience, scenarios, body: S.RunCreate):
    """Translate a v1 study into the current engine's request. The engine varies price, discount, channel,
    reference price and message across scenarios; the other offer fields must be the same."""
    from services.api.app import main as legacy  # lazy: main imports this router

    base = scenarios[0].offer
    for sc in scenarios[1:]:
        if diff := [f for f in SHARED_OFFER_FIELDS if getattr(sc.offer, f) != getattr(base, f)]:
            raise HTTPException(422, f"Scenario '{sc.name}' changes {diff}; the current engine can vary price, discount, "
                                     "channel, reference price and message only")
    f = audience.filters
    return legacy.Study(
        product=base.product, business_question=study.business_problem, category=base.category,
        governorate=f.governorate, area=f.area, notes=base.notes, unit=base.unit,
        purchases_per_month=base.purchases_per_month, channel=base.channel, reference_price=base.reference_price,
        n=audience.target_sample_size, rounds=body.rounds, repeats=body.repeats, engine=body.engine, seed=body.seed,
        scenarios=[legacy.Scenario(name=sc.name, price=sc.offer.list_price if sc.offer.list_price is not None else sc.offer.price,
                                   discount_pct=sc.offer.discount_pct, channel=sc.offer.channel,
                                   reference_price=sc.offer.reference_price, message=sc.offer.message)
                   for sc in scenarios])


def _round_stats(s, run_id, scenario_id=None):
    filt = {"run_id": run_id} | ({"scenario_id": scenario_id} if scenario_id else {})
    groups = {}
    for o in list_(s, S.OpinionState, **filt):
        groups.setdefault((o.scenario_id, o.round_number), []).append(o)
    out = []
    for (sid, rnd), xs in sorted(groups.items()):
        ints = [o.stated_intent for o in xs]
        m = sum(ints) / len(ints)
        out.append(S.RoundStat(scenario_id=sid, round_number=rnd, mean_intent=round(m, 2),
                               intent_sd=round(math.sqrt(sum((i - m) ** 2 for i in ints) / len(ints)), 2),
                               interested_pct=round(100 * sum(i >= 4 for i in ints) / len(ints), 1),
                               changed=sum(o.changed for o in xs)))
    return out


def _queue(db, request: dict, study_id, scenario_ids, sample_size, rounds, seed, engine, repeats) -> str:
    """Create the run row (status queued) in its own committed transaction."""
    from services.api.app import main as legacy
    run = S.SimulationRun(id=new_id("run"), study_id=study_id, scenario_ids=scenario_ids, status="queued", engine=engine,
                          sample_size=sample_size, rounds=rounds, seed=seed, repeats=repeats,
                          versions=S.RunVersions(**legacy.engine_versions(engine, seed, repeats), dataset=dataset_version(),
                                                 sampling_method="aggregate-calibrated-selection"))
    with db.session() as s:
        save(s, run, request=request, data_provenance=[], population_check=[], recommendations=[], created_at=now())
    return run.id


def inline_runs() -> bool:
    """Run inside the request instead of after it: on serverless hosts (Vercel) work after the response is not
    guaranteed. SES_RUN_MODE=inline|background; default inline on Vercel, background elsewhere."""
    import os
    mode = os.environ.get("SES_RUN_MODE") or ("inline" if os.environ.get("VERCEL") else "background")
    return mode == "inline"


async def _dispatch(background, db, run_id):
    if inline_runs():
        await _run_in_background(db, run_id)
    else:
        background.add_task(_run_in_background, db, run_id)


async def _run_in_background(db, run_id):
    try:
        await runner.start(db, run_id)
    except asyncio.CancelledError:  # cancelled by POST /runs/{id}/cancel; the runner already recorded it
        pass


@router.post("/studies/{study_id}/runs", response_model=S.SimulationRun, status_code=202)
async def create_run(study_id: str, background: BackgroundTasks, body: S.RunCreate = S.RunCreate(),
                     s: Session = Depends(session)):
    """Queue a run and return at once (202). Follow it with GET /runs/{id}/events (SSE) or GET /runs/{id}."""
    from services.api.app import main as legacy

    study = must_get(s, S.Study, study_id)
    if study.status not in ("approved", "completed"):
        raise HTTPException(409, "Approve the study design before running it (blueprint 7.1)")
    audience = latest_audience(s, study_id)
    if audience is None:
        raise HTTPException(409, "Define the audience before running the study")
    scenarios = study_scenarios(s, study_id)
    if not 1 <= len(scenarios) <= 6:
        raise HTTPException(409, "A run needs 1 to 6 scenarios")
    req = _legacy_request(study, audience, scenarios, body)
    req.engine = engine_for(req.engine)  # organisation privacy setting (M1-23)
    from .collaboration import check_quota
    check_quota(s, req.n)  # plan limits (M1-21)
    engine = legacy.resolve_engine(req.engine)  # fail fast (400) when LLM credentials are missing
    repeats = req.repeats or (3 if engine == "rules" else 1)
    db = database()
    rid = _queue(db, req.model_dump(), study_id, [x.id for x in scenarios], req.n, req.rounds, req.seed, engine, repeats)
    audit(s, "run.create", "run", rid, study_id=study_id, engine=engine)
    s.commit()  # release the write lock before the run writes (SQLite)
    await _dispatch(background, db, rid)
    s.expire_all()
    return must_get(s, S.SimulationRun, rid)


@router.post("/runs/{run_id}/retry", response_model=S.SimulationRun, status_code=202)
async def retry_run(run_id: str, background: BackgroundTasks, s: Session = Depends(session)):
    """Start a new run with the same request (same seed and scenarios) after a failure or cancellation."""
    old = must_get(s, S.SimulationRun, run_id)
    if old.status not in ("failed", "cancelled"):
        raise HTTPException(409, f"Only failed or cancelled runs can be retried; this run is {old.status}")
    row = s.get(M.SimulationRun, run_id)
    from .collaboration import check_quota
    check_quota(s, old.sample_size)  # plan limits (M1-21)
    request = {**{k: v for k, v in row.request.items() if not k.startswith("_")}, "_retry_of": run_id}
    db = database()
    rid = _queue(db, request, old.study_id, old.scenario_ids, old.sample_size, old.rounds, old.seed, old.engine, old.repeats)
    audit(s, "run.retry", "run", rid, retry_of=run_id)
    s.commit()  # release the write lock before the run writes (SQLite)
    await _dispatch(background, db, rid)
    s.expire_all()
    return must_get(s, S.SimulationRun, rid)


def _request_title(row) -> tuple[str, str]:
    """(title, product) of a run from its stored result, else from its request (queued, running or failed runs)."""
    from services.api.app.db import result_title, run_title
    if row.payload:
        return result_title(row.payload), row.payload.get("study", {}).get("product") or ""
    req = row.request or {}
    scen = req.get("scenarios") or [{"price": req.get("price_a", 0)}, {"price": req.get("price_b", 0)}]
    prices = [x.get("price", 0) * (1 - (x.get("discount_pct") or 0) / 100) for x in scen]
    return run_title(req, prices, row.engine, row.sample_size), req.get("product") or ""


@router.get("/runs", response_model=list[S.RunListEntry])
def list_runs(response: Response, limit: int = Query(30, ge=1, le=200), offset: int = Query(0, ge=0),
              study_id: str | None = None, status: RunStatus | None = None, s: Session = Depends(session)):
    """Every run the caller's organisation can see, newest first (issue #81). Runs without a study belong to the demo
    organisation, as everywhere else. X-Total-Count is the number of matching runs before paging."""
    from sqlalchemy import func
    from services.api.app.auth import DEFAULT_ORG
    from .deps import actor
    q = select(M.SimulationRun, M.Study.title).outerjoin(M.Study, M.Study.id == M.SimulationRun.study_id)
    a = actor()
    if a.via != "system":
        q = q.where(func.coalesce(M.Study.organization_id, DEFAULT_ORG) == a.organization_id)
    if study_id:
        q = q.where(M.SimulationRun.study_id == study_id)
    if status:
        q = q.where(M.SimulationRun.status == status)
    response.headers["X-Total-Count"] = str(s.scalar(select(func.count()).select_from(q.subquery())))
    rows = s.execute(q.order_by(M.SimulationRun.created_at.desc(), M.SimulationRun.id.desc()).limit(limit).offset(offset)).all()
    ids = {i for r, _ in rows for i in (r.scenario_ids or [])}
    names = dict(s.execute(select(M.Scenario.id, M.Scenario.name).where(M.Scenario.id.in_(ids))).all()) if ids else {}
    out = []
    for r, study_title in rows:
        title, product = _request_title(r)
        out.append(S.RunListEntry(
            id=r.id, legacy_run_id=r.legacy_run_id, study_id=r.study_id, study_title=study_title, title=title,
            product=product, status=r.status, engine=r.engine, sample_size=r.sample_size, rounds=r.rounds, seed=r.seed,
            scenario_ids=list(r.scenario_ids or []), scenario_names=[names.get(i, i) for i in r.scenario_ids or []],
            created_at=r.created_at, completed_at=r.completed_at, error=r.error))
    return out


@router.get("/runs/{run_id}", response_model=S.SimulationRun)
def get_run(run_id: str, s: Session = Depends(session)):
    return must_get(s, S.SimulationRun, run_id)


@router.post("/runs/{run_id}/cancel", response_model=S.SimulationRun)
def cancel_run(run_id: str, s: Session = Depends(session)):
    run = must_get(s, S.SimulationRun, run_id)
    if runner.is_terminal(run.status) or not runner.cancel(database(), run_id):
        raise HTTPException(409, f"Run is already {run.status}")
    s.expire_all()
    audit(s, "run.cancel", "run", run_id)
    return must_get(s, S.SimulationRun, run_id)


def _events_after(db, run_id, seq):
    with db.session() as s:
        rows = s.scalars(select(M.RunEvent).filter_by(run_id=run_id).where(M.RunEvent.seq > seq).order_by(M.RunEvent.seq)).all()
        status = s.get(M.SimulationRun, run_id).status
        return [S.RunEvent.model_validate({c: getattr(r, c) for c in S.RunEvent.model_fields}) for r in rows], status


@router.get("/runs/{run_id}/events", response_class=StreamingResponse,
            responses={200: {"content": {"text/event-stream": {}}, "description": "Server-Sent Events, one RunEvent each"}})
async def run_events(run_id: str, after: int = -1, last_event_id: str | None = Header(None), poll_ms: int = 250):
    """Live Server-Sent Events while the run executes; the stream ends after the final event.
    Resume with ?after=<seq> or the Last-Event-ID header."""
    db = database()
    with db.session() as s:
        must_get(s, S.SimulationRun, run_id)  # 404 for another organisation's run
    start = int(last_event_id) if last_event_id and last_event_id.isdigit() else after

    async def stream():
        seq = start
        while True:
            events, status = _events_after(db, run_id, seq)
            for e in events:
                seq = e.seq
                yield f"id: {e.seq}\nevent: {e.type}\ndata: {e.model_dump_json()}\n\n"
            if runner.is_terminal(status) and not events:
                return
            if not events:
                yield ": keep-alive\n\n"
                await asyncio.sleep(max(poll_ms, 50) / 1000)
    return StreamingResponse(stream(), media_type="text/event-stream")


# ------------------------------------------------------------------ analytics
@router.get("/runs/{run_id}/summary", response_model=S.RunSummary)
def summary(run_id: str, s: Session = Depends(session)):
    run = must_get(s, S.SimulationRun, run_id)
    row = s.get(M.SimulationRun, run_id)
    return S.RunSummary(run=run, scenario_results=[get(s, S.ScenarioResult, run_id, sid) for sid in run.scenario_ids],
                        recommendations=row.recommendations, data_provenance=row.data_provenance)


@router.get("/runs/{run_id}/segments", response_model=list[S.AnalysisResult])
def segments(run_id: str, scenario_id: str | None = None, s: Session = Depends(session)):
    must_get(s, S.SimulationRun, run_id)
    filt = {"run_id": run_id, "metric_name": "stated_intent_pct"} | ({"scenario_id": scenario_id} if scenario_id else {})
    return [r for r in list_(s, S.AnalysisResult, order_by="id", **filt) if r.segment_key != "all"]


@router.get("/runs/{run_id}/pricing", response_model=S.PricingResponse)
def pricing(run_id: str, scenario_id: str | None = None, s: Session = Depends(session)):
    must_get(s, S.SimulationRun, run_id)
    rows = list_(s, S.AnalysisResult, run_id=run_id, **({"scenario_id": scenario_id} if scenario_id else {}))
    curve = sorted([r for r in rows if r.metric_name.startswith("accept_pct@")],
                   key=lambda r: (r.scenario_id, float(r.metric_name.split("@")[1])))
    return S.PricingResponse(acceptance_curve=curve, willingness_to_pay=[r for r in rows if r.metric_name == "median_wtp_egp"])


@router.get("/runs/{run_id}/objections", response_model=list[S.ObjectionCount])
def objections(run_id: str, scenario_id: str | None = None, s: Session = Depends(session)):
    """Objections of agents who are not interested in the final round (derived from stored reactions)."""
    run = must_get(s, S.SimulationRun, run_id)
    out = []
    for sid in [scenario_id] if scenario_id else run.scenario_ids:
        final = list_(s, S.AgentReaction, run_id=run_id, scenario_id=sid, round_number=run.rounds)
        counts = Counter(o for r in final if r.structured_response.stated_purchase_intent != "interested"
                         for o in r.structured_response.objections if o != "none")
        out += [S.ObjectionCount(scenario_id=sid, key=k, label_ar=OBJECTIONS.get(k), count=c,
                                 pct=round(100 * c / max(len(final), 1), 1)) for k, c in counts.most_common()]
    return out


@router.get("/runs/{run_id}/social", response_model=S.SocialSummary)
def social(run_id: str, scenario_id: str | None = None, s: Session = Depends(session)):
    run = must_get(s, S.SimulationRun, run_id)
    stats = _round_stats(s, run_id, scenario_id)
    drop, flag = {}, {}
    for sid in {st.scenario_id for st in stats}:
        xs = [st for st in stats if st.scenario_id == sid]
        first = xs[0].intent_sd or 1
        drop[sid] = round(100 * (1 - xs[-1].intent_sd / first), 1)
        flag[sid] = drop[sid] > 35  # same rule as the engine's herding monitor
    filt = {"run_id": run_id} | ({"scenario_id": scenario_id} if scenario_id else {})
    mentions = Counter(p for o in list_(s, S.OpinionState, **filt) if o.changed for p in o.influenced_by)
    return S.SocialSummary(edges=list_(s, S.SocialEdge, run_id=run.id, order_by="id"), rounds=stats,
                           top_influencers=[S.Influencer(persona_id=p, mentions=c) for p, c in mentions.most_common(10)],
                           diversity_drop_pct=drop, herding_flag=flag)


@router.get("/runs/{run_id}/evidence", response_model=S.EvidenceGraph)
def evidence(run_id: str, s: Session = Depends(session)):
    """Evidence behind the run's results: question, population, data sources, scenarios, assumptions and outputs.
    Linking each recommendation to its evidence nodes is task M3-09, so `recommendations` is empty until then."""
    run = must_get(s, S.SimulationRun, run_id)
    row = s.get(M.SimulationRun, run_id)
    study = get(s, S.Study, run.study_id) if run.study_id else None
    nodes, edges = [], []
    node = lambda id_, kind, label, ref=None, status=None: nodes.append(S.EvidenceNode(id=id_, kind=kind, label=label, ref=ref, status=status))
    node("question", "business_question", study.business_problem if study else row.request.get("business_question") or row.request.get("product", ""))
    node("population", "population", f"{run.sample_size} simulated personas, {row.request.get('governorate')} ({row.request.get('area')})", ref=run.id)
    sources = {}
    for d in row.data_provenance:
        sources.setdefault(d["source"], set()).add(d["status"])
    for i, (src, statuses) in enumerate(sorted(sources.items())):
        node(f"data:{i}", "data_source", src, status=statuses.pop() if len(statuses) == 1 else None)
        edges.append(S.EvidenceEdge(source="population", target=f"data:{i}", relation="derived_from"))
    node("graph", "assumption", "Social network is modelled, not measured", status="assumption")
    for sid in run.scenario_ids:
        sc, res = get(s, S.Scenario, sid), get(s, S.ScenarioResult, run_id, sid)
        node(sid, "scenario", sc.name if sc else sid, ref=sid)
        edges += [S.EvidenceEdge(source="question", target=sid, relation="tested_in"),
                  S.EvidenceEdge(source=sid, target="population", relation="uses")]
        m = res.measures
        ci = res.stated_intent_interval
        label = (f"stated intent {m.stated_intent_pct.value}%" + (f" (95% CI {ci.lower:g}-{ci.upper:g})" if ci else "")
                 + f", confidence {res.confidence.label}")
        node(f"out:{sid}", "model_output", label, ref=sid, status=m.stated_intent_pct.status)
        node(f"conv:{sid}", "assumption", m.modelled_conversion_pct.method, status=m.modelled_conversion_pct.status)
        edges += [S.EvidenceEdge(source=f"out:{sid}", target=sid, relation="derived_from"),
                  S.EvidenceEdge(source=f"out:{sid}", target="graph", relation="uses"),
                  S.EvidenceEdge(source=f"conv:{sid}", target=f"out:{sid}", relation="derived_from")]
        if res.stability:
            node(f"stab:{sid}", "stability", f"{res.stability.runs} repeated runs, SD {res.stability.sd:g} points", ref=sid)
            edges.append(S.EvidenceEdge(source=f"stab:{sid}", target=f"out:{sid}", relation="supports"))
    return S.EvidenceGraph(run_id=run_id, nodes=nodes, edges=edges)


@router.get("/runs/{run_id}/council", response_model=S.CouncilReport, tags=["council"])
async def council(run_id: str, s: Session = Depends(session)):
    """Adversarial Consumer Council: analytical lenses, strongest objections, failure conditions, contradictory
    evidence, unanswered questions and experiments that could disprove the proposition (blueprint 7.10)."""
    from services.orchestrator.council import convene
    run = must_get(s, S.SimulationRun, run_id)
    if run.status != "completed":
        raise HTTPException(409, f"Run is {run.status}; the council reviews completed runs")
    return await convene(s, run_id, use_llm=llm_allowed())


@router.get("/runs/{run_id}/next-test", response_model=S.NextTestProposal, tags=["optimizer"])
def next_test(run_id: str, s: Session = Depends(session)):
    """Experiment Optimizer: ranked candidate tests from the run's uncertainty, with reasoning (blueprint 7.11)."""
    from services.orchestrator.optimizer import proposal
    from .deps import MAX_N
    run = must_get(s, S.SimulationRun, run_id)
    if run.status != "completed":
        raise HTTPException(409, f"Run is {run.status}; the optimizer reviews completed runs")
    return proposal(s, run_id, MAX_N)


@router.post("/runs/{run_id}/next-test/approve", response_model=S.SimulationRun, status_code=202, tags=["optimizer"])
async def approve_next_test(run_id: str, body: S.NextTestApprove, background: BackgroundTasks, s: Session = Depends(session)):
    """Approve one candidate: its scenario or sample size is added to the study and a new run is queued.
    Candidates that need real-world data cannot be run."""
    from services.api.app import main as legacy
    from services.orchestrator.optimizer import proposal
    from . import studies as api
    from .deps import MAX_N
    run = must_get(s, S.SimulationRun, run_id)
    cand = next((c for c in proposal(s, run_id, MAX_N).candidates if c.id == body.candidate_id), None)
    if cand is None:
        raise HTTPException(404, f"No candidate '{body.candidate_id}' for this run")
    if not cand.runnable:
        raise HTTPException(409, f"'{cand.title}' needs real-world data or information, not a simulation")
    if not run.study_id:
        raise HTTPException(409, "This run is not attached to a study")
    study = must_get(s, S.Study, run.study_id)
    audience = latest_audience(s, run.study_id)
    if cand.scenario:
        api.add_scenario(run.study_id, cand.scenario, s=s)
    if cand.sample_size:
        audience = api.set_audience(run.study_id, S.AudienceCreate(name=f"{audience.name or 'audience'} (x{cand.sample_size // audience.target_sample_size})",
                                                                   filters=audience.filters, target_sample_size=cand.sample_size), s=s)
    scenarios = study_scenarios(s, run.study_id)
    if len(scenarios) > 6:
        raise HTTPException(409, "A run takes at most 6 scenarios; remove one before adding this test")
    req = _legacy_request(study, audience, scenarios, S.RunCreate(engine=body.engine, seed=run.seed,
                                                                  repeats=cand.repeats or 0, rounds=run.rounds))
    req.engine = engine_for(req.engine)
    from .collaboration import check_quota
    check_quota(s, req.n)  # plan limits (M1-21)
    engine = legacy.resolve_engine(req.engine)
    repeats = req.repeats or (3 if engine == "rules" else 1)
    db = database()
    s.commit()  # the new scenario / audience must be visible to the runner's own session
    rid = _queue(db, {**req.model_dump(), "_next_test_of": run_id, "_candidate": cand.id, "_approved_by": body.approved_by},
                 run.study_id, [x.id for x in scenarios], req.n, req.rounds, req.seed, engine, repeats)
    await _dispatch(background, db, rid)
    return must_get(s, S.SimulationRun, rid)


@router.get("/legacy-runs/{legacy_run_id}/run", response_model=S.SimulationRun)
def run_for_legacy(legacy_run_id: int, s: Session = Depends(session)):
    """The v1 run behind a legacy run id (the id the web app's run picker uses)."""
    row = s.scalars(select(M.SimulationRun).filter_by(legacy_run_id=legacy_run_id).order_by(M.SimulationRun.created_at.desc())).first()
    if row is None:
        raise HTTPException(404, f"No v1 run for legacy run {legacy_run_id} (runs made before API v1 have none)")
    return must_get(s, S.SimulationRun, row.id)


def _run_payload(s, run_id):
    from services.api.app import main as legacy
    row = s.get(M.SimulationRun, run_id)
    if row.payload:
        return row.payload
    return legacy.load_payload(run_id)  # one resolver (issue #81): older runs whose result is in the sqlite table


@router.post("/runs/{run_id}/futures", tags=["parallel egypt"])
async def run_futures_for(run_id: str, body: S.FuturesRequest = S.FuturesRequest(), s: Session = Depends(session)):
    """Parallel Egypt (blueprint 7.9, M3-12): the run's own population under hypothetical market conditions.
    Every result is labelled "hypothetical, not a forecast"."""
    from services.simulation.scenarios.futures import run_futures
    run = must_get(s, S.SimulationRun, run_id)
    if run.status != "completed":
        raise HTTPException(409, f"Run is {run.status}; futures use a completed run's population")
    p = _run_payload(s, run_id)
    brief = p["variants"][0]["brief"]
    offer_keys = ("product", "category", "unit", "purchases_per_month", "channel", "price", "list_price", "discount_pct",
                  "reference_price", "message", "notes")
    base = {k: brief[k] for k in offer_keys if k in brief}
    context = {k: brief.get(k) for k in ("category_label", "city", "conversion_rate", "price_scale")} | {"seed": run.seed}
    try:
        return await run_futures(p["personas"], base, context, futures=body.futures, magnitudes=body.magnitudes,
                                 rounds=run.rounds, repeats=body.repeats, seed=run.seed, sensitivity=body.sensitivity,
                                 data_provenance=p.get("run_data", []))
    except ValueError as e:
        raise HTTPException(422, str(e))
