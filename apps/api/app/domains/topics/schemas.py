"""Topic Center request/response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TopicCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    angle: str = ""
    hook: str = ""
    pillar_id: uuid.UUID | None = None
    format: str = "short_video"
    objective: str = "awareness"
    talking_points: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)


class TopicPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    angle: str | None = None
    hook: str | None = None
    pillar_id: uuid.UUID | None = None
    format: str | None = None
    objective: str | None = None
    talking_points: list[str] | None = None
    evidence: list[str] | None = None
    notes: str | None = None
    scores: dict[str, int] | None = None
    scores_override: dict[str, int] | None = None


class TopicStatusIn(BaseModel):
    status: str


class TopicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    pillar_id: uuid.UUID | None
    strategy_id: uuid.UUID | None
    title: str
    angle: str
    hook: str
    format: str
    objective: str
    talking_points: list[str]
    evidence: list[Any]
    scores: dict[str, Any]
    scores_override: dict[str, Any]
    score_total: int
    score_rationale: str
    status: str
    source: str
    duplicate_of_id: uuid.UUID | None
    similarity: float | None
    task_id: uuid.UUID | None
    plan_id: uuid.UUID | None
    notes: str | None
    created_at: datetime


class GenerateTopicsIn(BaseModel):
    count: int = Field(default=8, ge=1, le=20)
    instruction: str | None = Field(default=None, max_length=1000)


class BatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    requested: int
    created_count: int
    duplicates_dropped: int
    research_mode: str
    summary: str | None
    plan_id: uuid.UUID | None
    created_at: datetime


class TopicStats(BaseModel):
    by_status: dict[str, int]
    total: int
