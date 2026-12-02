"""API contracts for task feedback. Version attribution is server-owned."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

FeedbackRating = Literal["useful", "not_useful"]
FeedbackOutcome = Literal["accepted", "rejected", "edited", "reported", "none"]
CitationDecision = Literal["used", "not_used", "uncertain"]
CitationSourceType = Literal["knowledge", "memory"]
_FEEDBACK_TAG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class FeedbackCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: FeedbackRating
    outcome: FeedbackOutcome = "none"
    tags: list[str] = Field(default_factory=list, max_length=10)
    comment: str | None = Field(default=None, max_length=2000)

    @field_validator("tags")
    @classmethod
    def _valid_tags(cls, tags: list[str]) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for tag in tags:
            if not _FEEDBACK_TAG.fullmatch(tag) or len(tag) > 48:
                raise ValueError("标签必须是小写 kebab-case，且不超过 48 个字符")
            if tag not in seen:
                seen.add(tag)
                result.append(tag)
        return sorted(result)


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    agent_key: str
    agent_version_id: uuid.UUID | None
    rating: FeedbackRating
    outcome: FeedbackOutcome
    tags: list[str]
    comment: str | None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class FeedbackOutcomeBucketOut(BaseModel):
    outcome: str
    count: int


class FeedbackTagBucketOut(BaseModel):
    tag: str
    count: int


class FeedbackGroupOut(BaseModel):
    agent_key: str
    agent_version_id: uuid.UUID | None
    version_label: str | None
    total: int
    useful_count: int
    not_useful_count: int
    # Observation only: not an evaluation score and not a promotion gate.
    useful_rate: float | None
    outcomes: list[FeedbackOutcomeBucketOut]
    tags: list[FeedbackTagBucketOut]


class FeedbackSummaryOut(BaseModel):
    items: list[FeedbackGroupOut]
    total: int
    next_cursor: str | None = None


class CitationFeedbackCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    citation_id: str = Field(min_length=1, max_length=64)
    decision: CitationDecision
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("citation_id")
    @classmethod
    def _valid_citation_id(cls, value: str) -> str:
        value = value.strip()
        if not value or any(c in value for c in ("\n", "\r", "\t")):
            raise ValueError("citation_id 不能为空或包含控制字符")
        return value


class CitationFeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    citation_id: str
    citation_title: str
    source_type: CitationSourceType
    agent_key: str
    agent_version_id: uuid.UUID | None
    decision: CitationDecision
    note: str | None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class CitationDecisionBucketOut(BaseModel):
    decision: CitationDecision
    count: int


class CitationAgentGroupOut(BaseModel):
    agent_key: str
    agent_version_id: uuid.UUID | None
    version_label: str | None
    total: int
    used: int
    not_used: int
    uncertain: int
    used_rate: float | None
    decisions: list[CitationDecisionBucketOut]


class CitationSummaryOut(BaseModel):
    items: list[CitationAgentGroupOut]
    total: int
    next_cursor: str | None = None
