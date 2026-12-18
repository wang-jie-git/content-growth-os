"""Brand Center request/response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class BrandCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = None
    industry: str | None = Field(default=None, max_length=120)
    website: str | None = None
    facts: dict[str, Any] | None = None


class BrandPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    industry: str | None = Field(default=None, max_length=120)
    website: str | None = None
    facts: dict[str, Any] | None = None


class SectionStatus(BaseModel):
    key: str
    label: str
    hint: str
    essential: bool
    filled: bool


class Completeness(BaseModel):
    sections: list[SectionStatus]
    score: float
    filled: int
    total: int
    essential_missing: list[str]
    ready: bool


class BrandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    industry: str | None
    website: str | None
    status: str
    facts: dict[str, Any]
    created_at: datetime


class BrandListItem(BrandOut):
    current_version: int | None = None
    latest_version: int | None = None
    completeness_score: float | None = None
    essential_missing: list[str] = []


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    brand_id: uuid.UUID
    version: int
    profile_json: dict[str, Any]
    summary: str | None
    completeness: dict[str, Any]
    status: str
    source: str
    task_id: uuid.UUID | None
    restored_from_id: uuid.UUID | None
    revision: int
    created_at: datetime
    approved_at: datetime | None


class ProfileUpdate(BaseModel):
    profile_json: dict[str, Any]
    # Optimistic concurrency: send the revision you last saw. Omit to opt out.
    expected_revision: int | None = Field(default=None, ge=0)


class ApproveRequest(BaseModel):
    override_reason: str | None = Field(default=None, max_length=500)


class DiffItem(BaseModel):
    key: str
    label: str
    before: Any
    after: Any


class BrandDetailOut(BaseModel):
    brand: BrandOut
    current_profile: ProfileOut | None
    latest_profile: ProfileOut | None
    profiles_count: int
    completeness: Completeness | None
    interview_progress: dict[str, Any]


class InterviewQuestion(BaseModel):
    key: str
    label: str
    hint: str


class InterviewOut(BaseModel):
    id: uuid.UUID
    status: str
    questions: list[InterviewQuestion]
    answers: list[dict[str, Any]]
    answered: int
    total: int


class InterviewAnswerIn(BaseModel):
    question_key: str
    answer: str | None = None


class GenerateDnaIn(BaseModel):
    instruction: str | None = Field(default=None, max_length=2000)
    include_current: bool = False


class ContextPreviewOut(BaseModel):
    context: dict[str, Any]
    note: Literal["prompt_payload"] = "prompt_payload"
