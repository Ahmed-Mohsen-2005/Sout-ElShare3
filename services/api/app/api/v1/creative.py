"""Creative comparison (issue #79, blueprint 7.6, 8.9): POST /creative/compare queues a job, GET returns it.

The comparison logic is M3's (services/simulation/creative/compare.py): each creative runs as a scenario on the same
population and seeds; dimensions come from a fixed rubric; an LLM, when allowed, only writes observations. This module
validates and screens the request, stores the job per organisation, runs it and maps the engine's scenario ids back
to the request's creative ids.
"""
import asyncio
import base64
import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from services.api.app import schemas as S
from services.api.app.db import Database, get, save
from services.api.app.db import models as M

from . import deps
from .deps import MAX_N, actor, audit, check_filters, database, engine_for, must_get, now, session

router = APIRouter(tags=["creative"])
log = logging.getLogger("ses")
TEXT_FIELDS = ("name", "message", "slogan", "brand_name", "product_description")
STORYBOARD_TEXT = ("text", "voiceover", "visual")
TASKS: dict[str, asyncio.Task] = {}


def creative_ids(body: S.CreativeCompareRequest) -> list[str]:
    return [c.id or f"C{i + 1}" for i, c in enumerate(body.creatives)]


def screen_text(body: S.CreativeCompareRequest) -> str:
    """Every text field a person wrote: creatives, storyboard scenes and the offer."""
    parts = [body.offer.product, body.offer.message]
    for c in body.creatives:
        parts += [getattr(c, f) or "" for f in TEXT_FIELDS]
        for scene in c.storyboard or []:
            parts += [str(scene.get(k) or "") for k in STORYBOARD_TEXT]
    return " ".join(p for p in parts if p)


def upload_path(upload_id: str):
    """(path, media type) of an upload, or (None, None). Ids are generated; nothing else reaches the filesystem."""
    from .uploads import EXT, ID, upload_dir
    if not ID.match(upload_id or ""):
        return None, None
    for media, ext in EXT.items():
        p = upload_dir() / f"{upload_id}{ext}"
        if p.exists():
            return p, media
    return None, None


def _get_job(s: Session, job_id: str) -> S.CreativeJob:
    row = s.get(M.CreativeJob, job_id)
    a = actor()
    if row is None or not (a.via == "system" or row.organization_id == a.organization_id):
        raise HTTPException(404, f"Creative comparison '{job_id}' not found")
    return get(s, S.CreativeJob, job_id)


@router.post("/creative/compare", response_model=S.CreativeJob, status_code=202)
async def create_comparison(body: S.CreativeCompareRequest, background: BackgroundTasks, s: Session = Depends(session)):
    """Queue a comparison of 2 to 6 creatives (first = baseline) and return at once (202); poll
    GET /creative/compare/{id}. With SES_RUN_MODE=inline (serverless) the job is finished in the response."""
    from services.api.app import main as legacy
    from services.orchestrator.guardrails import blocked_detail, decide, rule_screen
    from services.population.data_sources import CATS
    from services.simulation.creative import storyboard as SB
    from .runs import inline_runs

    if body.offer.category not in CATS:
        raise HTTPException(422, f"Unknown category '{body.offer.category}'")
    if body.sample_size > MAX_N:
        raise HTTPException(422, f"Sample size above {MAX_N}; raise SES_MAX_AGENTS to allow it")
    if getattr(deps, "demo_caps", None):  # public-demo caps (issue #80) when that module has them
        deps.demo_caps(n=body.sample_size, rounds=body.rounds, repeats=body.repeats, creatives=len(body.creatives))
    check_filters(body.audience)
    for c in body.creatives:
        if c.storyboard is not None:
            try:
                SB.validate(c.storyboard)
            except ValueError as e:
                raise HTTPException(422, f"Creative '{c.name}': {e}")
        if c.image_upload_id:
            if not deps.org_settings().allow_uploads:
                raise HTTPException(403, "Your organisation does not allow uploads (organisation settings)")
            if upload_path(c.image_upload_id)[0] is None:
                raise HTTPException(404, f"Upload '{c.image_upload_id}' not found")
    if body.study_id:
        must_get(s, S.Study, body.study_id)
    g = decide(rule_screen(screen_text(body)))
    if g.decision == "block":
        raise HTTPException(422, blocked_detail(g))
    engine = legacy.resolve_engine(engine_for(body.engine))  # 403 when the organisation disallows LLM, 400 without keys

    job = S.CreativeJob(id=f"cr-{uuid.uuid4().hex[:12]}", status="queued", request=body, engine_used=engine,
                        guardrail=g, created_at=now())
    save(s, job, organization_id=actor().organization_id, study_id=body.study_id)
    audit(s, "creative.compare", "creative_job", job.id, engine=engine, creatives=len(body.creatives))
    s.commit()  # visible to the job's own session (SQLite write lock released)
    db = database()
    if inline_runs():
        await execute(db, job.id)
    else:
        background.add_task(execute, db, job.id)
    s.expire_all()
    return _get_job(s, job.id)


@router.get("/creative/compare/{job_id}", response_model=S.CreativeJob)
def get_comparison(job_id: str, s: Session = Depends(session)):
    """The job and, once completed, its result. A failed job is 200 with status 'failed' and the error."""
    return _get_job(s, job_id)


def _context(body: S.CreativeCompareRequest) -> dict:
    from services.api.app import main as legacy
    from services.population.data_sources import CATS
    place = legacy._place_label(legacy.Study(governorate=body.audience.governorate, area=body.audience.area, city=""))
    return {"category_label": CATS[body.offer.category]["label"], "city": place, "conversion_rate": 0.3,
            "seed": body.seed}


def _creatives(body: S.CreativeCompareRequest) -> list[dict]:
    out = []
    for cid, c in zip(creative_ids(body), body.creatives):
        d = {k: v for k, v in c.model_dump(exclude={"image_upload_id"}).items() if v not in (None, "")}
        d["id"] = cid
        if c.image_upload_id:
            p, media = upload_path(c.image_upload_id)
            if p is None:
                raise ValueError(f"upload '{c.image_upload_id}' was deleted before the comparison ran")
            d["image"] = {"media_type": media, "data": base64.b64encode(p.read_bytes()).decode()}
        out.append(d)
    return out


def map_result(raw: dict, body: S.CreativeCompareRequest) -> S.CreativeComparison:
    """The engine names creatives by scenario id (S0..S5); the API uses the request's ids."""
    ids = creative_ids(body)
    by_scenario = {row["creative_id"]: ids[i] for i, row in enumerate(raw["creatives"])}
    rows = [{**row, "scenario_id": row["creative_id"], "creative_id": by_scenario[row["creative_id"]]}
            for row in raw["creatives"]]
    return S.CreativeComparison.model_validate({**raw, "creatives": rows, "best": by_scenario.get(raw["best"], raw["best"]),
                                                "sample_size": body.sample_size, "seed": body.seed})


async def execute(db: Database, job_id: str):
    """Run one queued job to completed or failed. ValueError (bad input the engine refuses) is not retryable."""
    from services.population.personas import build_population
    from services.simulation.creative.compare import compare_creatives
    TASKS[job_id] = asyncio.current_task()
    try:
        with db.session() as s:
            row = s.get(M.CreativeJob, job_id)
            body = S.CreativeCompareRequest.model_validate(row.request)
            engine = row.engine_used or "rules"
            row.status, row.started_at = "running", now()
        try:
            f = body.audience
            people = build_population(n=body.sample_size, governorate=f.governorate, area=f.area,
                                      category=body.offer.category, seed=body.seed)
            raw = await compare_creatives(people, body.offer.model_dump(exclude_none=True), _creatives(body),
                                          _context(body), engine=engine, rounds=body.rounds, repeats=body.repeats,
                                          seed=body.seed, exposures=body.exposures)
            result = map_result(raw, body)
            update = {"status": "completed", "result": result.model_dump(mode="json"), "error": None}
        except Exception as e:  # never pretend the comparison succeeded
            log.warning("creative comparison failed", extra={"fields": {"job": job_id, "error": type(e).__name__}})
            update = {"status": "failed", "error": {"type": type(e).__name__, "message": str(e)[:1000],
                                                    "retryable": not isinstance(e, ValueError)}}
        with db.session() as s:
            row = s.get(M.CreativeJob, job_id)
            for k, v in {**update, "completed_at": now()}.items():
                setattr(row, k, v)
    finally:
        TASKS.pop(job_id, None)


def recover_interrupted(db: Database) -> int:
    """Mark jobs a stopped server left queued or running as failed and retryable."""
    with db.session() as s:
        rows = s.scalars(select(M.CreativeJob).where(M.CreativeJob.status.in_(("queued", "running")))).all()
        for row in rows:
            if row.id in TASKS:
                continue
            row.status, row.completed_at = "failed", now()
            row.error = {"type": "Interrupted", "message": "The server stopped before the comparison finished",
                         "retryable": True}
        return len(rows)
