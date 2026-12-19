"""In-process asynchronous run executor with persisted progress events (task M1-05, blueprint 8.6, 12.2, 17.2).

Lifecycle: queued -> running -> completed | failed | cancelled. Every event is written to run_events as it
happens, so the SSE endpoint can stream it live and a client can resume after a disconnect. A failed run
keeps its error (type, message, retryable) and can be retried as a new run with the same request.
Runs left queued/running by a stopped server are marked failed ("interrupted") on the next start.
"""
import asyncio
import math
from fastapi import HTTPException
from sqlalchemy import func, select

from services.api.app import schemas as S
from services.api.app.db import Database, get, import_legacy_run, save
from services.api.app.db import models as M

from .deps import now

TASKS: dict[str, asyncio.Task] = {}
_executor = None  # tests may replace the engine call


def set_executor(fn):
    """fn(request: dict, progress) -> awaitable result dict. None restores the real engine."""
    global _executor
    _executor = fn


async def _execute(request: dict, progress):
    if _executor is not None:
        return await _executor(request, progress)
    from services.api.app import main as legacy  # lazy: main imports the router
    return await legacy.execute_study(legacy.Study(**request), progress)


class EventLog:
    """Appends RunEvent rows with consecutive seq numbers, one short transaction per event."""

    def __init__(self, db: Database, run_id: str):
        self.db, self.run_id = db, run_id
        with db.session() as s:
            last = s.scalar(select(func.max(M.RunEvent.seq)).filter_by(run_id=run_id))
        self.seq = -1 if last is None else last

    def emit(self, type_, payload=None, scenario_id=None, round_number=None, persona_id=None):
        self.seq += 1
        with self.db.session() as s:
            save(s, S.RunEvent(run_id=self.run_id, seq=self.seq, type=type_, scenario_id=scenario_id,
                               round_number=round_number, persona_id=persona_id, payload=payload or {},
                               created_at=now()))


def _set(db, run_id, **fields):
    with db.session() as s:
        row = s.get(M.SimulationRun, run_id)
        for k, v in fields.items():
            setattr(row, k, v)


def round_shares(intents: list, interests: list) -> dict:
    """Stated intent (intent >= 4) and interest for one round (issue #82). Interest uses the stored interest score
    (>= 0.5) only when every agent has one; otherwise intent >= 3 for the whole group, and the method says so."""
    n = len(intents) or 1
    stated = round(100 * sum(i >= 4 for i in intents) / n, 1)
    if intents and all(x is not None for x in interests):
        interest, method = round(100 * sum(x >= 0.5 for x in interests) / n, 1), "interest_score>=0.5"
    else:
        interest, method = round(100 * sum(i >= 3 for i in intents) / n, 1), "intent>=3"
    return {"stated_intent_pct": stated, "interest_pct": interest, "interest_method": method,
            "interested_pct": stated}  # deprecated alias of stated_intent_pct, kept for one release


def _variant_events(log: EventLog, sid: str, rounds: list, people: list):
    """Per-agent and per-round events for one completed scenario (control room feed)."""
    names = {p["id"]: p["name"] for p in people}
    for rnd, rr in enumerate(rounds):
        for pid, r in rr.items():
            log.emit("agent_reacted", {"name": names.get(pid), "decision": r["decision"], "intent": r["intent"],
                                       "wtp_egp": r["wtp_egp"], "reason": r["reason"], "objection": r["objection"],
                                       "influenced_by": r.get("influenced_by", [])},
                     scenario_id=sid, round_number=rnd, persona_id=pid)
        ints = [r["intent"] for r in rr.values()]
        m = sum(ints) / len(ints)
        log.emit("round_completed", {"mean_intent": round(m, 2),
                                     "intent_sd": round(math.sqrt(sum((i - m) ** 2 for i in ints) / len(ints)), 2),
                                     **round_shares(ints, [(r.get("scores") or {}).get("interest") for r in rr.values()])},
                 scenario_id=sid, round_number=rnd)


async def execute(db: Database, run_id: str):
    """Run a queued run to completion, failure or cancellation."""
    with db.session() as s:
        row = s.get(M.SimulationRun, run_id)
        request, scenario_ids, study_id = dict(row.request), list(row.scenario_ids), row.study_id
        created_at = row.created_at
    log = EventLog(db, run_id)
    started = now()
    _set(db, run_id, status="running", started_at=started)
    log.emit("run_started", {"engine": request.get("engine"), "sample_size": request.get("n"),
                             "scenarios": len(scenario_ids), "retry_of": request.get("_retry_of")})

    def progress(event: dict):
        t = event.get("type")
        if t == "population_built":
            log.emit("log", {"message": f"population built: {event['n']} simulated personas"})
        elif t == "variant_completed":
            sid = scenario_ids[event["scenario_index"]]
            if event["repeat"] == 0:
                _variant_events(log, sid, event["rounds"], event["people"])
                log.emit("scenario_completed", {"repeat": 0}, scenario_id=sid)
            else:
                log.emit("log", {"message": f"stability repeat {event['repeat']} done"}, scenario_id=sid)
        elif t:  # finer engine events (when services/simulation reports them)
            log.emit("log", {k: v for k, v in event.items() if isinstance(v, (str, int, float, bool, type(None)))})

    try:
        engine_request = {k: v for k, v in request.items() if not k.startswith("_")}
        result = await _execute(engine_request, progress)
        with db.session() as s:
            import_legacy_run(s, result, run_id=run_id, study_id=study_id, scenario_ids=scenario_ids)
            row = s.get(M.SimulationRun, run_id)
            row.started_at, row.created_at = started, created_at
            row.request = {**request, "engine": result["engine"]}  # the engine actually used, for exact replay
            if study_id and (st := get(s, S.Study, study_id)):
                save(s, st.model_copy(update={"status": "completed", "updated_at": now()}))
        log.emit("run_completed", {"status": "completed", "seconds": result.get("seconds")})
    except asyncio.CancelledError:
        _set(db, run_id, status="cancelled", completed_at=now())
        log.emit("run_cancelled", {"status": "cancelled"})
        raise
    except Exception as e:  # keep the error for inspection; never pretend the run succeeded
        msg = e.detail if isinstance(e, HTTPException) else str(e)
        retryable = not (isinstance(e, HTTPException) and e.status_code in (400, 422))
        _set(db, run_id, status="failed", completed_at=now(),
             error={"type": type(e).__name__, "message": str(msg)[:1000], "retryable": retryable})
        log.emit("run_failed", {"status": "failed", "error": str(msg)[:1000], "retryable": retryable})
    finally:
        TASKS.pop(run_id, None)


def start(db: Database, run_id: str) -> asyncio.Task:
    task = asyncio.get_running_loop().create_task(execute(db, run_id))
    TASKS[run_id] = task
    return task


def cancel(db: Database, run_id: str) -> bool:
    """Cancel a queued or running run. Returns False if it is not active in this process."""
    task = TASKS.get(run_id)
    if task is not None and not task.done():
        task.cancel()
        return True
    with db.session() as s:
        row = s.get(M.SimulationRun, run_id)
        if row is not None and row.status == "queued":
            row.status, row.completed_at = "cancelled", now()
            return True
    return False


def recover_interrupted(db: Database) -> int:
    """Mark runs a stopped server left queued/running as failed and retryable."""
    with db.session() as s:
        rows = s.scalars(select(M.SimulationRun).where(M.SimulationRun.status.in_(("queued", "running")))).all()
        for row in rows:
            if row.id in TASKS:
                continue
            row.status, row.completed_at = "failed", now()
            row.error = {"type": "Interrupted", "message": "The server stopped before the run finished", "retryable": True}
        return len(rows)


def is_terminal(status: str) -> bool:
    return status in ("completed", "failed", "cancelled")

