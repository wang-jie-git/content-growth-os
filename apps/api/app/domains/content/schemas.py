"""Content Studio request/response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ContentCreateFromTopic(BaseModel):
    title: str | None = Field(default=None, max_length=300)


class ContentPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    content_type: str | None = None
    platform: str | None = None
    objective: str | None = None
    planned_shoot_at: datetime | None = None
    planned_publish_at: datetime | None = None
    publish_url: str | None = None


class ContentStatusIn(BaseModel):
    status: str


class VersionIn(BaseModel):
    content_json: dict[str, Any]
    change_summary: str | None = Field(default=None, max_length=300)


ContentAiActionKind = Literal[
    "rewrite_section",
    "strengthen_hook",
    "shorten",
    "add_evidence_placeholder",
    "change_tone",
    "rewrite_cta",
]


class ContentAiActionIn(BaseModel):
    action: ContentAiActionKind
    target_section_index: int | None = Field(default=None, ge=0, le=50)
    instruction: str | None = Field(default=None, max_length=800)


class GeneratePlatformCopyIn(BaseModel):
    platform: str | None = None


class GenerateScriptIn(BaseModel):
    platform: str | None = None
    content_type: str | None = None
    script_mode: str | None = Field(default=None, max_length=40)


class GenerateVariantsIn(BaseModel):
    count: int = Field(default=3, ge=2, le=4)
    instruction: str | None = Field(default=None, max_length=800)


class ContentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    topic_id: uuid.UUID | None
    pillar_id: uuid.UUID | None
    title: str
    content_type: str
    platform: str
    objective: str
    status: str
    current_version_id: uuid.UUID | None
    planned_shoot_at: datetime | None
    planned_publish_at: datetime | None
    actual_published_at: datetime | None
    created_at: datetime


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    content_id: uuid.UUID
    version: int
    content_json: dict[str, Any]
    plain_text: str | None
    change_summary: str | None
    source: str
    task_id: uuid.UUID | None
    created_at: datetime


class Readiness(BaseModel):
    ready: bool
    blockers: list[str]
    warnings: list[str]
    placeholders: list[str]
    section_count: int
    duration: int


class ContentDetailOut(BaseModel):
    content: ContentOut
    topic_title: str | None
    current_version: VersionOut | None
    versions_count: int
    readiness: Readiness | None


class DiffItem(BaseModel):
    key: str
    label: str
    before: Any
    after: Any
