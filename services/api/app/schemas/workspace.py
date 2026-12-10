"""Organizations, users and the audit log (blueprint 14.1, Module L). Auth itself is M1-20 (P2)."""
from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from .common import Id, Schema

Role = Literal["owner", "admin", "analyst", "viewer"]


class Organization(Schema):
    id: Id
    name: str
    plan: str = "hackathon"
    created_at: datetime


class User(Schema):
    id: Id
    organization_id: Id
    email: str
    display_name: str
    role: Role = "analyst"
    created_at: datetime


class AuditEvent(Schema):
    id: Id
    organization_id: Id
    user_id: Id
    action: str = Field(description="e.g. 'study.approve', 'run.cancel', 'report.download'")
    resource_type: str
    resource_id: Id
    timestamp: datetime
    metadata: dict[str, Any] = {}


class Workspace(Schema):
    id: Id
    organization_id: Id
    name: str
    created_at: datetime
