"""Topic Center request/response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TopicCreate(BaseModel):
    """Field names follow blueprint §7.9."""

    title: str = Field(min_length=1, max_length=300)
    premise: str = ""
    audience_pain: str = ""
    content_goal: str = ""
    format: str = "short_video"
    hook_idea: str = ""
    key_points: list[str] = Field(default_factory=list)
    evidence_notes: list[str] = Field(default_factory=list)
    cta: str = ""
    source_refs: list[dict[str, Any]] = Field(default_factory=list)
    pillar_id: uuid.UUID | None = None


class TopicPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    premise: str | None = None
    audience_pain: str | None = None
    content_goal: str | None = None
    hook_idea: str | None = None
    cta: str | None = None
    pillar_id: uuid.UUID | None = None
    format: str | None = None
    key_points: list[str] | None = None
    evidence_notes: list[Any] | None = None
    source_refs: list[Any] | None = None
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
    premise: str
    audience_pain: str
    content_goal: str
    hook_idea: str
    cta: str
    format: str
    key_points: list[str]
    evidence_notes: list[Any]
    source_refs: list[Any]
    score: dict[str, Any] = Field(default_factory=dict, description="蓝图 §7.9 的 score（scores + explanation 投影）")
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
