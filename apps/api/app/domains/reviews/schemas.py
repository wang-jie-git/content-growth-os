"""Review request/response contracts."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ReviewDecision = Literal["approved", "needs_revision", "rejected"]
ReviewType = Literal["brand", "quality", "factuality", "safety", "user"]


class ReviewCreateIn(BaseModel):
    decision: ReviewDecision
    review_type: ReviewType = "quality"
    version_id: uuid.UUID | None = Field(default=None, description="缺省为当前版本；旧版本审核不能放行当前版本")
    score: float | None = Field(default=None, ge=0, le=5)
    findings: list[str] = Field(default_factory=list, max_length=50)
    notes: str | None = Field(default=None, max_length=2000)


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    content_id: uuid.UUID
    version_id: uuid.UUID | None
    reviewer_user_id: uuid.UUID | None
    review_type: str
    score: float | None
    findings: list[dict[str, Any]]
    decision: str
    notes: str | None
    created_at: datetime


class ReviewSummaryOut(BaseModel):
    current_version_id: uuid.UUID | None
    latest: ReviewOut | None
    approval_ready: bool
    approval_blockers: list[str]


class ReviewListOut(BaseModel):
    items: list[ReviewOut]
    total: int
    next_cursor: str | None
    summary: ReviewSummaryOut


class ScriptReviewPlanOut(BaseModel):
    plan: dict[str, Any]
    nodes: list[dict[str, Any]]
    approvals: list[dict[str, Any]]
