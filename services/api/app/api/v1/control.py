"""Control room: pause, resume, step, replay and seek over a run's events, and round snapshots
(task M1-06, blueprint 8.6, 8.13).

A playback session is a cursor over the run's stored events (run_events). It works the same on a run that
is still executing (it never passes the latest event the engine has produced) and on a finished run.
Pausing the engine itself would need cooperation from services/simulation; this controls what the control
room shows, which is labelled as a simulated replay.
"""
import asyncio
import time
import uuid
from dataclasses import dataclass, field

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from services.api.app import schemas as S
from services.api.app.db import list_
from services.api.app.db import models as M

from . import runner
from .deps import database, must_get, session
from .runs import _events_after, _round_stats

router = APIRouter(tags=["control room"])
MAX_SESSIONS = 200
MAX_STREAM_SECONDS = 3600


@dataclass
class Playback:
    run_id: str
    cursor: int = -1
    playing: bool = True
    speed: float = 20.0
    pending_steps: int = 0
    step_unit: str = "event"
    created: float = field(default_factory=time.time)


SESSIONS: dict[str, Playback] = {}


def _latest(db, run_id):
    with db.session() as s:
        seq = s.scalar(select(func.max(M.RunEvent.seq)).filter_by(run_id=run_id))
        return (-1 if seq is None else seq), s.get(M.SimulationRun, run_id).status


def _state(db, sid: str, pb: Playback) -> S.PlaybackState:
    latest, status = _latest(db, pb.run_id)
    return S.PlaybackState(session_id=sid, run_id=pb.run_id, state="playing" if pb.playing else "paused",
                           cursor=pb.cursor, speed=pb.speed, pending_steps=pb.pending_steps, step_unit=pb.step_unit,
                           latest_seq=latest, run_status=status)


def _owned(run_id: str):
    with database().session() as s:
        must_get(s, S.SimulationRun, run_id)  # 404 for another organisation's run


def _session(run_id: str, sid: str) -> Playback:
    pb = SESSIONS.get(sid)
    if pb is None or pb.run_id != run_id:
        raise HTTPException(404, f"No playback session '{sid}' for run '{run_id}'")
    return pb


@router.post("/runs/{run_id}/playback", response_model=S.PlaybackState, status_code=201)
def create_playback(run_id: str, body: S.PlaybackCreate = S.PlaybackCreate(), s: Session = Depends(session)):
    must_get(s, S.SimulationRun, run_id)
    if len(SESSIONS) >= MAX_SESSIONS:  # drop the oldest sessions
        for k in sorted(SESSIONS, key=lambda k: SESSIONS[k].created)[: len(SESSIONS) - MAX_SESSIONS + 1]:
            SESSIONS.pop(k)
    sid = f"pb-{uuid.uuid4().hex[:10]}"
    SESSIONS[sid] = Playback(run_id=run_id, cursor=body.start_after, playing=not body.paused, speed=body.speed)
    return _state(database(), sid, SESSIONS[sid])


@router.post("/runs/{run_id}/playback/{session_id}", response_model=S.PlaybackState)
def control_playback(run_id: str, session_id: str, body: S.PlaybackControl):
    _owned(run_id)
    pb = _session(run_id, session_id)
    if body.action == "pause":
        pb.playing, pb.pending_steps = False, 0
    elif body.action == "resume":
        pb.playing, pb.pending_steps = True, 0
    elif body.action == "step":
        pb.playing, pb.pending_steps, pb.step_unit = False, pb.pending_steps + body.steps, body.unit
    elif body.action == "replay":
        pb.cursor, pb.playing, pb.pending_steps = -1, True, 0
    elif body.action == "seek":
        if body.seq is None:
            raise HTTPException(422, "seek needs seq")
        pb.cursor, pb.pending_steps = body.seq, 0
    if body.speed is not None:
        pb.speed = body.speed
    return _state(database(), session_id, pb)


@router.get("/runs/{run_id}/playback/{session_id}", response_model=S.PlaybackState)
def get_playback(run_id: str, session_id: str):
    _owned(run_id)
    return _state(database(), session_id, _session(run_id, session_id))


@router.get("/runs/{run_id}/playback/{session_id}/events", response_class=StreamingResponse,
            responses={200: {"content": {"text/event-stream": {}}, "description": "Paced Server-Sent Events"}})
async def playback_events(run_id: str, session_id: str, close_when_idle: bool = False):
    """Events at the session's speed, honouring pause and steps. With close_when_idle the stream ends when
    nothing can be sent (paused with no steps left, or caught up with a finished run)."""
    _owned(run_id)
    pb = _session(run_id, session_id)
    db = database()

    async def stream():
        started = time.time()
        while time.time() - started < MAX_STREAM_SECONDS:
            if SESSIONS.get(session_id) is not pb:
                return  # session dropped
            can_send = pb.playing or pb.pending_steps > 0
            events, status = _events_after(db, run_id, pb.cursor) if can_send else ([], None)
            if events:
                e = events[0]
                pb.cursor = e.seq
                if not pb.playing:
                    if pb.step_unit == "event" or e.type in ("round_completed", "run_completed", "run_failed", "run_cancelled"):
                        pb.pending_steps -= 1
                yield f"id: {e.seq}\nevent: {e.type}\ndata: {e.model_dump_json()}\n\n"
                await asyncio.sleep(1 / pb.speed if pb.playing else 0)
                continue
            if status is None:
                _, status = _latest(db, run_id)
            idle = (not can_send) or runner.is_terminal(status)
            if idle and close_when_idle:
                return
            yield ": keep-alive\n\n"
            await asyncio.sleep(0.2)
    return StreamingResponse(stream(), media_type="text/event-stream")


@router.get("/runs/{run_id}/snapshot", response_model=S.RoundSnapshot)
def snapshot(run_id: str, scenario_id: str, round_number: int, s: Session = Depends(session)):
    """Every agent's decision and reason in one scenario at one round (replay jump for stored runs)."""
    run = must_get(s, S.SimulationRun, run_id)
    if scenario_id not in run.scenario_ids:
        raise HTTPException(404, f"Scenario '{scenario_id}' is not in run '{run_id}'")
    if not 0 <= round_number <= run.rounds:
        raise HTTPException(404, f"Round {round_number} outside 0..{run.rounds}")
    reactions = list_(s, S.AgentReaction, run_id=run_id, scenario_id=scenario_id, round_number=round_number, order_by="persona_id")
    if not reactions:
        raise HTTPException(409, f"Run is {run.status}; no stored reactions for this round yet")
    stats = next(x for x in _round_stats(s, run_id, scenario_id) if x.round_number == round_number)
    return S.RoundSnapshot(run_id=run_id, scenario_id=scenario_id, round_number=round_number, stats=stats, agents=[
        S.AgentSnapshot(persona_id=r.persona_id, decision=r.structured_response.stated_purchase_intent,
                        intent=r.structured_response.intent, objections=list(r.structured_response.objections),
                        reason=r.generated_explanation, influenced_by=list(r.structured_response.influenced_by))
        for r in reactions])
