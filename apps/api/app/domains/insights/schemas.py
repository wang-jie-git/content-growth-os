"""Phase 8 schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class MetricRowIn(BaseModel):
    metric_date: str
    values: dict[str, Any] = Field(default_factory=dict)
    raw: dict[str, Any] = Field(default_factory=dict)


class MetricsCommitIn(BaseModel):
    project_id: uuid.UUID | None = None
    platform: str = Field(min_length=1, max_length=40)
    source: str = Field(default="platform_export", max_length=32)
    rows: list[MetricRowIn]


class MetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    publishing_record_id: uuid.UUID | None
    project_id: uuid.UUID | None
    platform: str
    metric_date: date | None
    source: str
    views: int | None
    likes: int | None
    comments: int | None
    shares: int | None
    followers_gained: int | None
    completion_rate: float | None
    avg_watch_seconds: float | None
    raw_metrics: dict[str, Any] | None


class InsightIn(BaseModel):
    status: str


class InsightOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None
    content_id: uuid.UUID | None
    insight_type: str
    title: str
    facts: list[dict[str, Any]]
    hypotheses: list[dict[str, Any]]
    recommendations: list[dict[str, Any]]
    confidence: str
    source_metrics_ids: list[str]
    status: str
    task_id: uuid.UUID | None
    created_at: datetime
