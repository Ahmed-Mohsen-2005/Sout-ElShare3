"""Orchestrator endpoints (task M1-07): one call from brief to the approval gate, one call from approval to report."""
from fastapi import APIRouter, BackgroundTasks, HTTPException

from services.api.app import schemas as S
from services.orchestrator import pipeline

from .deps import MAX_N, database, demo_caps, llm_allowed, must_get

router = APIRouter(tags=["orchestrator"])


@router.post("/pipeline", response_model=S.PipelineState, status_code=201)
async def start_pipeline(body: S.PipelineStart):
    """Create a study from a free-text idea and run brief and study design, then stop at the approval gate.
    The proposed design, scenarios and audience are saved for the user to review and edit."""
    return await pipeline.start(database(), body.text, body.title, use_llm=llm_allowed(), max_n=_max_n())


def _max_n() -> int:
    """The designer never proposes a sample above the public-demo cap (issue #80)."""
    from services.api.app.auth import public_demo
    from .deps import demo_limits
    return min(MAX_N, demo_limits()["max_n"]) if public_demo() else MAX_N


@router.get("/pipeline/{study_id}", response_model=S.PipelineState)
def get_pipeline(study_id: str):
    with database().session() as s:
        must_get(s, S.Study, study_id)  # 404 for another organisation's study
    state = pipeline.load_state(database(), study_id)
    if state is None:
        raise HTTPException(404, f"No pipeline for study '{study_id}'")
    return state


async def _resume(db, study_id, body):
    await pipeline.resume(db, study_id, body)


@router.post("/pipeline/{study_id}/resume", response_model=S.PipelineState, status_code=202)
async def resume_pipeline(study_id: str, background: BackgroundTasks, body: S.PipelineResume = S.PipelineResume()):
    """After approval: simulate, analyse, run trust checks and build the report. Poll GET /pipeline/{id}
    (or follow the run's SSE events) while it runs."""
    db = database()
    with db.session() as s:
        must_get(s, S.Study, study_id)
        from .studies import latest_audience
        aud = latest_audience(s, study_id)
        demo_caps(n=aud.target_sample_size if aud else None)  # public demo (issue #80); the pipeline runs 3 rounds
    state = pipeline.check_resumable(db, study_id)
    from .runs import inline_runs
    if inline_runs():  # serverless (Vercel): finish inside the request
        return await pipeline.resume(db, study_id, body)
    background.add_task(_resume, db, study_id, body)
    return state
