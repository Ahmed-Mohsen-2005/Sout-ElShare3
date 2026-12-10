"""Runs, progress events and run analytics (blueprint 15.1).

Runs execute synchronously on the current engine (services/simulation) and are stored as v1 rows.
Asynchronous execution with live progress is task M1-05; until then a run's events are written when it ends.
"""
import json
import math
from collections import Counter

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from services.api.app import schemas as S
from services.api.app.db import get, import_legacy_run, list_, save
from services.api.app.db import models as M
from services.simulation.simulate import OBJECTIONS

from .deps import must_get, new_id, now, session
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


def _write_events(s, run: S.SimulationRun):
    """Events of a finished synchronous run (marked live=False); M1-05 streams them while the run executes."""
    t = now()
    events = [("run_started", None, None, {"engine": run.engine, "sample_size": run.sample_size, "live": False})]
    for st in _round_stats(s, run.id):
        events.append(("round_completed", st.scenario_id, st.round_number, {**st.model_dump(), "live": False}))
    for sid in run.scenario_ids:
        res = get(s, S.ScenarioResult, run.id, sid)
        events.append(("scenario_completed", sid, None, {"measures": res.measures.model_dump(mode="json"), "live": False}))
    events.append(("run_completed", None, None, {"status": run.status, "live": False}))
    for seq, (typ, sid, rnd, payload) in enumerate(events):
        save(s, S.RunEvent(run_id=run.id, seq=seq, type=typ, scenario_id=sid, round_number=rnd, payload=payload, created_at=t))


@router.post("/studies/{study_id}/runs", response_model=S.SimulationRun, status_code=201)
async def create_run(study_id: str, body: S.RunCreate = S.RunCreate(), s: Session = Depends(session)):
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
    result = await legacy.study(_legacy_request(study, audience, scenarios, body))  # raises HTTPException on failure
    rid = import_legacy_run(s, result, run_id=new_id("run"), study_id=study_id, scenario_ids=[x.id for x in scenarios])
    run = get(s, S.SimulationRun, rid)
    _write_events(s, run)
    save(s, study.model_copy(update={"status": "completed", "updated_at": now()}))
    return run


@router.get("/runs/{run_id}", response_model=S.SimulationRun)
def get_run(run_id: str, s: Session = Depends(session)):
    return must_get(s, S.SimulationRun, run_id)


@router.post("/runs/{run_id}/cancel", response_model=S.SimulationRun)
def cancel_run(run_id: str, s: Session = Depends(session)):
    run = must_get(s, S.SimulationRun, run_id)
    if run.status not in ("queued", "running", "paused"):
        raise HTTPException(409, f"Run is already {run.status}")
    row = s.get(M.SimulationRun, run_id)
    row.status, row.completed_at = "cancelled", now()
    return get(s, S.SimulationRun, run_id)


@router.get("/runs/{run_id}/events", response_class=StreamingResponse,
            responses={200: {"content": {"text/event-stream": {}}, "description": "Server-Sent Events, one RunEvent each"}})
def run_events(run_id: str, after: int = -1, last_event_id: str | None = Header(None), s: Session = Depends(session)):
    """Server-Sent Events. Resume with ?after=<seq> or the Last-Event-ID header."""
    must_get(s, S.SimulationRun, run_id)
    start = int(last_event_id) if last_event_id and last_event_id.isdigit() else after
    rows = s.scalars(select(M.RunEvent).filter_by(run_id=run_id).where(M.RunEvent.seq > start).order_by(M.RunEvent.seq))
    events = [S.RunEvent.model_validate({c: getattr(r, c) for c in S.RunEvent.model_fields}) for r in rows]

    def stream():
        for e in events:
            yield f"id: {e.seq}\nevent: {e.type}\ndata: {e.model_dump_json()}\n\n"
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
