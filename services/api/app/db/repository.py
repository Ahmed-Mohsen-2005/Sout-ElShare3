"""Save and load v1 schema objects. Rows are validated through the Pydantic schemas in both directions, so
nothing that breaks a contract can be written or read back.

    save(s, scenario)                         # insert or update
    save(s, persona, run_id=run.id)           # extra columns that are not in the schema (keys, replay data)
    get(s, schemas.Persona, run.id, "A-001")  # primary key, in column order
    list_(s, schemas.AgentReaction, run_id=run.id, round_number=0)
"""
from typing import Optional, Type, TypeVar

from pydantic import BaseModel
from sqlalchemy import JSON, select
from sqlalchemy.orm import Session

from services.api.app import schemas as S

from . import models as M

T = TypeVar("T", bound=BaseModel)

TABLE = {
    S.Organization: M.Organization, S.User: M.User, S.AuditEvent: M.AuditEvent, S.Study: M.Study,
    S.AudienceDefinition: M.AudienceDefinition, S.Scenario: M.Scenario, S.SimulationRun: M.SimulationRun,
    S.Persona: M.Persona, S.AgentReaction: M.AgentReaction, S.OpinionState: M.OpinionState,
    S.SocialEdge: M.SocialEdge, S.RunEvent: M.RunEvent, S.AnalysisResult: M.AnalysisResult,
    S.ScenarioResult: M.ScenarioResult, S.Benchmark: M.Benchmark, S.ValidationResult: M.ValidationResult,
    S.Report: M.Report, S.Workspace: M.Workspace, S.SavedAudience: M.SavedAudience,
    S.AbuseReport: M.AbuseReport, S.Comment: M.Comment, S.CreativeJob: M.CreativeJob,
}
ATTR = {"metadata": "metadata_"}                 # schema field -> ORM attribute, where they differ
VERSION_FIELDS = [f for f in S.RunVersions.model_fields if f not in ("seed", "repeats")]


def _is_json(table, attr):
    return isinstance(table.__mapper__.columns[attr].type, JSON)


def to_row(obj: BaseModel, **extra):
    table = TABLE[type(obj)]
    obj = type(obj).model_validate(obj.model_dump())  # re-validate: objects built with model_construct skip checks
    py, js = obj.model_dump(), obj.model_dump(mode="json")
    data = {}
    for k in py:
        if isinstance(obj, S.SimulationRun) and k == "versions":
            data.update({f"v_{f}": py["versions"][f] for f in VERSION_FIELDS})
            continue
        attr = ATTR.get(k, k)
        data[attr] = js[k] if _is_json(table, attr) else py[k]
    data.update(extra)
    return table(**data)


def from_row(schema: Type[T], row) -> T:
    data = {}
    for k in schema.model_fields:
        if schema is S.SimulationRun and k == "versions":
            v = {f: getattr(row, f"v_{f}") for f in VERSION_FIELDS}
            data[k] = {**v, "seed": row.seed, "repeats": row.repeats}
            continue
        data[k] = getattr(row, ATTR.get(k, k))
    return schema.model_validate(data)


def save(s: Session, obj: BaseModel, **extra):
    row = s.merge(to_row(obj, **extra))
    s.flush()
    return row


def save_all(s: Session, objs, **extra):
    for o in objs:
        s.merge(to_row(o, **extra))
    s.flush()


def get(s: Session, schema: Type[T], *pk) -> Optional[T]:
    row = s.get(TABLE[schema], pk if len(pk) > 1 else pk[0])
    return from_row(schema, row) if row is not None else None


def list_(s: Session, schema: Type[T], order_by: Optional[str] = None, **filters) -> list[T]:
    table = TABLE[schema]
    q = select(table).filter_by(**filters)
    if order_by:
        q = q.order_by(getattr(table, order_by))
    return [from_row(schema, r) for r in s.scalars(q)]
