"""Phase 7 schemas (blueprint §7.14 / §7.15)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class UploadUrlIn(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=3, max_length=120)
    size_bytes: int = Field(gt=0)
    project_id: uuid.UUID | None = None
    content_id: uuid.UUID | None = None
    brand_id: uuid.UUID | None = None
    tags: list[str] = Field(default_factory=list)
    source: str | None = None
    usage_rights_notes: str | None = None


class UploadUrlOut(BaseModel):
    asset: AssetOut
    upload_url: str
    method: str
    expires_at: int


class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    mime_type: str | None
    size_bytes: int | None
    asset_type: str
    tags: list[str]
    source: str | None
    usage_rights_notes: str | None
    project_id: uuid.UUID | None
    content_id: uuid.UUID | None
    created_at: datetime


class AssetPatch(BaseModel):
    tags: list[str] | None = None
    source: str | None = None
    usage_rights_notes: str | None = None
    content_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None


class ReadinessCheck(BaseModel):
    key: str
    label: str
    ok: bool
    detail: str
    blocking: bool


class ReadinessOut(BaseModel):
    ready: bool
    checks: list[ReadinessCheck]
    blockers: list[str]
    warnings: list[str]
    publishing_supported: bool
    note: str
    platform: str
    connector_configured: bool
    connector_id: str | None = None
    platform_copy: dict[str, Any] | None = None
    # Present only when a brand/platform change invalidates this piece (ADR-0042).
    stale_marks: list[dict[str, Any]] | None = None


class PublishRecordIn(BaseModel):
    platform: str = Field(min_length=1, max_length=40)
    published_at: datetime
    post_url: str | None = None
    account_name: str | None = Field(default=None, max_length=160)
    notes: str | None = None


class PublishRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    content_id: uuid.UUID
    platform: str
    published_at: datetime
    post_url: str | None
    account_name: str | None
    notes: str | None
    created_at: datetime


class ScheduleIn(BaseModel):
    planned_shoot_at: datetime | None = None
    planned_publish_at: datetime | None = None


class CalendarEntry(BaseModel):
    content_id: str
    title: str
    platform: str
    status: str
    project_id: str
    kind: str
    at: datetime


UploadUrlOut.model_rebuild()
_ = Any

# ------------------------------------------------------------------ publish requests
class PublishRequestIn(BaseModel):
    """Only content choices are accepted here. No status, no approval fields."""

    platform: str | None = None
    scheduled_for: datetime | None = None
    note: str | None = Field(default=None, max_length=2000)


class ApproveRequestIn(BaseModel):
    # Edit-then-Approve: the approver may correct the body in the same step.
    body_override: str | None = None
    note: str | None = Field(default=None, max_length=2000)


class ExecuteRequestIn(BaseModel):
    live: bool = False


class PublishRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    content_id: uuid.UUID
    platform: str
    status: str
    payload_json: dict[str, Any]
    readiness_json: dict[str, Any] | None
    scheduled_for: datetime | None
    proposed_by: uuid.UUID | None
    approved_by: uuid.UUID | None
    approved_at: datetime | None
    executed_at: datetime | None
    external_receipt: str | None
    error_code: str | None
    error_message: str | None
    expires_at: datetime
    note: str | None
    created_at: datetime


class ExecuteResultOut(BaseModel):
    """``sent`` is the only field a caller should trust that anything left the system."""

    mode: str
    sent: bool
    connector: str | None
    would_send: dict[str, Any]
    blockers: list[str]
    request: PublishRequestOut
