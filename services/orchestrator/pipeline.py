"""Orchestrator pipeline (task M1-07, blueprint 6, 9.1, 9.2): one explicit state object passed through the
study nodes, saved after every node, stopping at the human approval gate.

    brief -> study_design -> user_approval (stop) || resume -> population_sampling -> persona_construction
    -> individual_simulation -> social_rounds -> scenario_comparison -> statistical_analysis -> trust_checks
    -> decision_report

Nodes are async functions over a run context; graph.py wires the same nodes as a LangGraph graph (M1-16)
and the plain driver runs them in sequence (SES_ORCHESTRATOR=plain). The five simulation nodes run inside one
engine call (services/simulation); each records what the engine produced.
"""
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select

from services.api.app import schemas as S
from services.api.app.db import Database, get, list_, save
from services.api.app.db import models as M

from .brief import screened_brief
from .design import propose

SIM_NODES = ["population_sampling", "persona_construction", "individual_simulation", "social_rounds", "scenario_comparison"]


def _now():
    return datetime.now(timezone.utc)


def new_state(study_id: str) -> S.PipelineState:
    return S.PipelineState(study_id=study_id, status="running", nodes=[S.NodeRecord(node=n) for n in S.PIPELINE_NODES])


def save_state(db: Database, state: S.PipelineState):
    with db.session() as s:
        s.merge(M.PipelineStateRow(study_id=state.study_id, state=state.model_dump(mode="json"), updated_at=_now()))


def load_state(db: Database, study_id: str) -> S.PipelineState | None:
    with db.session() as s:
        row = s.get(M.PipelineStateRow, study_id)
        return None if row is None else S.PipelineState.model_validate(row.state)


def _mark(db, state: S.PipelineState, node: str, status: str, detail: str = ""):
    rec = next(r for r in state.nodes if r.node == node)
    rec.status, rec.detail = status, detail
    rec.finished_at = _now() if status in ("done", "failed") else None
    save_state(db, state)


# ------------------------------------------------------------------ nodes
# Each node takes the run context (a dict: db, inputs and what earlier nodes produced) and returns the keys it
# adds. The plain driver and the LangGraph graph (graph.py) call the same functions.

async def node_brief(ctx: dict) -> dict:
    from services.api.app.api.v1 import studies as api  # endpoint functions reused as plain functions
    db, text, title = ctx["db"], ctx["text"], ctx.get("title")
    brief, usages = await screened_brief(text, use_llm=ctx["use_llm"])  # blocked uses raise 422 before anything is stored
    with db.session() as s:
        study = api.create_study(S.StudyCreate(title=title or text.strip()[:80], business_problem=text.strip()[:2000],
                                               objective="Compare the alternatives in the brief"), s=s)
    state = new_state(study.id)
    save_state(db, state)
    _mark(db, state, "brief", "running")
    state.llm_usage += [{"node": "brief", **u} for u in usages]
    if brief.guardrail and brief.guardrail.requires_human_review:
        state.warnings.append("Flagged for human review: " + "; ".join(f.reason for f in brief.guardrail.findings))
    with db.session() as s:
        st = get(s, S.Study, study.id)
        save(s, st.model_copy(update={"brief": brief, "title": title or brief.study_name, "updated_at": _now()}))
    _mark(db, state, "brief", "done", f"parsed by {brief.parsed_by}; {len(brief.missing_information)} missing item(s), "
                                      f"{len(brief.contradictions)} contradiction(s)")
    return {"study_id": study.id, "study_brief": brief, "state": state}


async def node_study_design(ctx: dict) -> dict:
    """Proposal saved for the user to edit; never approved here."""
    from services.api.app.api.v1 import studies as api
    db, state, brief, sid = ctx["db"], ctx["state"], ctx["study_brief"], ctx["study_id"]
    _mark(db, state, "study_design", "running")
    engine = "llm" if ctx["use_llm"] else "rules"
    with db.session() as s:
        design, scenarios, plan, warnings, usage = await propose(brief, engine=engine, rounds=3, max_n=ctx["max_n"],
                                                                use_llm=ctx["use_llm"])
        if usage:
            state.llm_usage.append({"node": "study_design", **usage})
        state.warnings += warnings
        created = []
        if not api.study_scenarios(s, sid):
            created = [api.add_scenario(sid, sc, s=s).id for sc in scenarios]
        if api.latest_audience(s, sid) is None:
            api.set_audience(sid, S.AudienceCreate(filters=S.AudienceFilters(governorate=brief.geographic_scope),
                                                   target_sample_size=design.proposed_sample_size), s=s)
        api.set_design(sid, design.model_copy(update={"scenario_ids": created}), s=s)
    _mark(db, state, "study_design", "done", f"{len(design.research_questions)} questions, {len(design.hypotheses)} "
                                             f"proposed hypotheses, {len(created)} scenarios, n = {design.proposed_sample_size}")
    return {}


async def node_user_approval(ctx: dict) -> dict:
    """The human gate: continue only if a person approved the study; otherwise stop and say what is needed."""
    db, sid = ctx["db"], ctx["study_id"]
    state = ctx.get("state") or load_state(db, sid)
    with db.session() as s:
        study = get(s, S.Study, sid)
    if study.status == "approved":
        _mark(db, state, "user_approval", "done", f"approved by {study.design.approved_by or 'user'} at {study.design.approved_at}")
        state.status = "running"
        save_state(db, state)
        return {"state": state, "approved": True}
    brief = study.brief
    blocked = brief.missing_information if brief else []
    review = bool(brief and brief.guardrail and brief.guardrail.requires_human_review)
    _mark(db, state, "user_approval", "waiting",
          "approve with POST /api/v1/studies/{id}/approve, then resume"
          + (f"; approval is blocked until the brief states: {', '.join(blocked)}" if blocked else "")
          + ("; flagged for human review: approve with review_acknowledged=true" if review else ""))
    state.status = "awaiting_approval"
    save_state(db, state)
    return {"state": state, "approved": False}


async def node_simulation(ctx: dict) -> dict:
    """Population sampling, persona construction, first reactions, social rounds and scenario comparison run in one
    engine call; each of the five nodes then records what the engine produced."""
    from services.api.app import main as legacy
    from services.api.app.api.v1 import runner, studies as api
    from services.api.app.api.v1.runs import _legacy_request, _queue
    db, state, sid, body = ctx["db"], ctx["state"], ctx["study_id"], ctx["body"]
    with db.session() as s:
        study = get(s, S.Study, sid)
        audience, scenarios = api.latest_audience(s, sid), api.study_scenarios(s, sid)
    for n in SIM_NODES:
        _mark(db, state, n, "running")
    from services.api.app.api.v1.deps import engine_for
    req = _legacy_request(study, audience, scenarios, S.RunCreate(engine=body.engine, seed=body.seed))
    req.engine = engine_for(req.engine)  # organisation privacy setting (M1-23)
    from services.api.app.api.v1.collaboration import check_quota
    with db.session() as qs:
        check_quota(qs, req.n)  # plan limits (M1-21)
    engine = legacy.resolve_engine(req.engine)
    repeats = req.repeats or (3 if engine == "rules" else 1)
    rid = _queue(db, req.model_dump(), sid, [x.id for x in scenarios], req.n, req.rounds, req.seed, engine, repeats)
    state.run_id = rid
    save_state(db, state)
    await runner.execute(db, rid)
    with db.session() as s:
        run = get(s, S.SimulationRun, rid)
        if run.status != "completed":
            for n in SIM_NODES:
                _mark(db, state, n, "failed", f"run {run.status}: {run.error.message if run.error else ''}")
            state.status = "failed"
            save_state(db, state)
            return {"run_id": rid, "run_ok": False}
        personas = list_(s, S.Persona, run_id=rid)
        facts = len(personas[0].facts) if personas else 0
        details = {
            "population_sampling": f"{run.sample_size} simulated personas; {audience.weighting_method}",
            "persona_construction": f"{len(personas)} personas with {facts} provenance-tagged facts each",
            "individual_simulation": f"first reactions for {run.sample_size} agents x {len(run.scenario_ids)} scenarios ({run.engine} engine)",
            "social_rounds": f"{run.rounds} word-of-mouth rounds over a modelled network, herding control on",
            "scenario_comparison": f"{len(run.scenario_ids)} scenarios on the same population and seed {run.seed}",
        }
    for n in SIM_NODES:
        _mark(db, state, n, "done", details[n])
    return {"run_id": rid, "run_ok": True}


async def node_statistical_analysis(ctx: dict) -> dict:
    db, state, rid = ctx["db"], ctx["state"], ctx["run_id"]
    with db.session() as s:
        n_results = s.scalar(select(func.count()).select_from(M.AnalysisResult).filter_by(run_id=rid))
        recs = s.get(M.SimulationRun, rid).recommendations
    _mark(db, state, "statistical_analysis", "done",
          f"{n_results} stored metrics with methods; {len(recs)} recommendations from structured results")
    return {}


CLAIMS_CHECK = "Every number in the report traces to a stored result"


async def node_trust_checks(ctx: dict) -> dict:
    """Deterministic checks on the stored run, then the Trust Agent over the report text (issue #77). A failed check
    marks the node failed and adds a warning; the report is still built so the user sees what failed."""
    from services.api.app.api.v1.trust_reports import _report_html, review_report, snapshot_trust_status
    from services.orchestrator.trust import trust_status
    db, state, rid = ctx["db"], ctx["state"], ctx["run_id"]
    with db.session() as s:
        status = snapshot_trust_status(s, rid) or trust_status()
        checks = trust_checks(s, rid, status)
        review = review_report(s, rid, _report_html(s, rid))
    if review is None:
        checks.append(S.TrustCheck(check="Trust Agent review", passed=False,
                                   detail="Trust Agent error: the review raised; the report is not reviewed"))
    else:
        checks += [S.TrustCheck(check=c["check"], passed=bool(c["passed"]), detail=c["detail"])
                   for c in review["checks"] if c["id"] != "claims"]
        cl = review.get("claims") or {}
        bad = [f"{u.get('value')} {u.get('unit') or ''}: {u.get('context', '')}".replace("  ", " ")
               for u in (cl.get("unsupported") or [])[:10]]
        checks.append(S.TrustCheck(
            check=CLAIMS_CHECK, passed="claims" not in review["failed_checks"] and review.get("claims") is not None,
            detail=f"unsupported-claim rate {review.get('unsupported_claim_rate')}"
                   + (f"; unsupported: {'; '.join(bad)}" if bad else "")))
    state.trust_checks = checks
    failed = [c.check for c in checks if not c.passed]
    detail = f"{len(checks) - len(failed)} of {len(checks)} checks passed" + (f"; failed: {', '.join(failed)}" if failed else "")
    if failed:
        state.warnings.append(f"Trust checks failed: {', '.join(failed)}. The report is marked not final.")
    _mark(db, state, "trust_checks", "failed" if failed else "done", detail)
    return {"trust_review": review}


async def node_decision_report(ctx: dict) -> dict:
    from services.api.app.api.v1.trust_reports import make_report
    db, state, rid = ctx["db"], ctx["state"], ctx["run_id"]
    with db.session() as s:
        report = make_report(rid, s, review=ctx.get("trust_review"))
    state.report_id = report.id
    _mark(db, state, "decision_report", "done", f"{len(report.sections)} sections, {report.storage_location}")
    state.status = "completed"
    save_state(db, state)
    return {}


AFTER_RUN = [node_statistical_analysis, node_trust_checks, node_decision_report]


# ------------------------------------------------------------------ drivers
def use_graph() -> bool:
    """SES_ORCHESTRATOR=plain forces the plain driver; otherwise LangGraph runs the nodes when installed."""
    import os
    if os.environ.get("SES_ORCHESTRATOR", "graph").lower() == "plain":
        return False
    try:
        import langgraph  # noqa: F401
        return True
    except ImportError:
        return False


async def _plain(ctx: dict) -> dict:
    steps = [node_brief, node_study_design] if "study_id" not in ctx else []
    for step in steps + [node_user_approval]:
        ctx |= await step(ctx)
    if not ctx["approved"]:
        return ctx
    ctx |= await node_simulation(ctx)
    if ctx["run_ok"]:
        for step in AFTER_RUN:
            ctx |= await step(ctx)
    return ctx


async def _drive(ctx: dict) -> S.PipelineState:
    if use_graph():
        from .graph import run_graph
        ctx = await run_graph(ctx)
    else:
        ctx = await _plain(ctx)
    return load_state(ctx["db"], ctx["study_id"])


async def start(db: Database, text: str, title: str | None, use_llm: bool, max_n: int) -> S.PipelineState:
    """Phase 1: brief and study design, then stop at the approval gate."""
    return await _drive({"db": db, "text": text, "title": title, "use_llm": use_llm, "max_n": max_n})


async def resume(db: Database, study_id: str, body: S.PipelineResume) -> S.PipelineState:
    """Phase 2, after approval: simulation, analysis, trust checks, report."""
    return await _drive({"db": db, "study_id": study_id, "body": body, "state": load_state(db, study_id)})


# ------------------------------------------------------------------ trust checks
def trust_checks(s, run_id: str, status: dict | None = None) -> list[S.TrustCheck]:
    """Deterministic checks on the stored run; the Trust Agent's review of the report runs in node_trust_checks.
    `status` is the trust status snapshot (M2's measured benchmark), read now if not given."""
    if status is None:
        from services.orchestrator.trust import trust_status
        status = trust_status()
    run = get(s, S.SimulationRun, run_id)
    personas = list_(s, S.Persona, run_id=run_id)
    results = [get(s, S.ScenarioResult, run_id, sid) for sid in run.scenario_ids]
    bm = status.get("benchmark")
    bm_detail = (f"measured benchmark: MAE {bm['mae_pts']:g} points over {bm['questions']} questions" if bm
                 else "no measured hold-out benchmark")
    no_source = sum(1 for p in personas for f in p.facts if not f.source)
    checks = [
        ("Every persona fact has a status and a source", no_source == 0,
         f"{sum(len(p.facts) for p in personas)} facts on {len(personas)} personas; {no_source} without a source"),
        ("Actual purchases are empty (no real sales data loaded)",
         all(r.measures.actual_purchases.value is None for r in results), "never filled from simulated intent"),
        ("Modelled conversion is labelled as an assumption",
         all(r.measures.modelled_conversion_pct.status == "assumption" for r in results), "assumed intent-to-purchase rate"),
        ("No confidence label above moderate without a measured benchmark",
         bm is not None or all(r.confidence.label != "higher" for r in results),
         f"{bm_detail}; labels: {', '.join(r.confidence.label for r in results)}"),
        ("Run can be replayed (seed and dataset version stored)",
         run.versions.dataset is not None, f"seed {run.seed}, dataset {run.versions.dataset}"),
        ("No LLM call fell back to the rules engine", run.cost.llm_fallbacks == 0,
         f"{run.cost.llm_calls} LLM calls, {run.cost.llm_fallbacks} fallbacks"),
    ]
    from services.api.app.api.v1.runs import social
    soc = social(run_id, s=s)
    herded = [sid for sid, f in soc.herding_flag.items() if f]
    checks.append(("No herding collapse in word of mouth", not herded,
                   f"spread fell by more than 35% in {len(herded)} of {len(soc.herding_flag)} scenario(s)"))
    return [S.TrustCheck(check=c, passed=bool(ok), detail=d) for c, ok, d in checks]


def check_resumable(db: Database, study_id: str) -> S.PipelineState:
    state = load_state(db, study_id)
    if state is None:
        raise HTTPException(404, f"No pipeline for study '{study_id}'")
    if state.status != "awaiting_approval":
        raise HTTPException(409, f"Pipeline is {state.status}, not awaiting approval")
    with db.session() as s:
        if get(s, S.Study, study_id).status != "approved":
            raise HTTPException(409, "Approve the study first: POST /api/v1/studies/{id}/approve")
    return state
