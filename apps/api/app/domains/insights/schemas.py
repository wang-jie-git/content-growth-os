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


class ManualMetricIn(BaseModel):
    """One hand-entered post metric row.

    ``publishing_record_id`` is required: a manual number must name the post it belongs
    to, otherwise it would be merged with account-level exports. Same post + date +
    platform overwrites the previous manual row (one canonical hand entry per day).
    """

    publishing_record_id: uuid.UUID
    project_id: uuid.UUID | None = None
    platform: str = Field(min_length=1, max_length=40)
    metric_date: date
    views: int | None = Field(default=None, ge=0)
    likes: int | None = Field(default=None, ge=0)
    comments: int | None = Field(default=None, ge=0)
    shares: int | None = Field(default=None, ge=0)
    followers_gained: int | None = None
    completion_rate: float | None = Field(default=None, ge=0, le=100)
    avg_watch_seconds: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=2000)

    def has_values(self) -> bool:
        return any(
            v is not None
            for v in (
                self.views,
                self.likes,
                self.comments,
                self.shares,
                self.followers_gained,
                self.completion_rate,
                self.avg_watch_seconds,
            )
        )


class ManualMetricOut(BaseModel):
    metric: MetricOut
    # "created" or "updated" so the operator knows whether a same-day entry was replaced.
    effect: str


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


class InsightCreate(BaseModel):
    """A manually entered, provenance-carrying insight. AI insights come from workflows."""

    project_id: uuid.UUID | None = None
    content_id: uuid.UUID | None = None
    insight_type: str = Field(default="observation", max_length=48)
    title: str = Field(min_length=1, max_length=240)
    facts: list[dict[str, Any]] = Field(default_factory=list)
    hypotheses: list[dict[str, Any]] = Field(default_factory=list)
    recommendations: list[dict[str, Any]] = Field(default_factory=list)
    confidence: str = Field(default="low", pattern="^(low|medium|high)$")
    source_metrics_ids: list[str] = Field(default_factory=list)


class InsightIn(BaseModel):
    status: str


class InsightPatch(BaseModel):
    """Human corrections to an AI proposal. Status changes stay on the dedicated endpoint."""

    title: str | None = Field(default=None, min_length=1, max_length=240)
    facts: list[dict[str, Any]] | None = None
    hypotheses: list[dict[str, Any]] | None = None
    recommendations: list[dict[str, Any]] | None = None
    confidence: str | None = Field(default=None, pattern="^(low|medium|high)$")


class PublishedContentOut(BaseModel):
    publishing_record_id: uuid.UUID
    content_id: uuid.UUID
    project_id: uuid.UUID
    title: str
    content_type: str
    platform: str
    published_at: datetime
    post_url: str | None
    account_name: str | None
    latest_metric: MetricOut | None = None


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
