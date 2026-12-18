"""Project / strategy / plan request-response schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domains.projects.models import BUYER_TYPES, MARKETS, PLATFORMS


class ProjectCreate(BaseModel):
    brand_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    objective: str = "awareness"
    primary_platform: str = "xiaohongshu"
    market: str | None = None
    locale: str | None = None
    buyer_type: str | None = None
    target_audience: dict[str, Any] = Field(default_factory=dict)
    start_date: date | None = None
    end_date: date | None = None
    cadence: dict[str, Any] = Field(default_factory=dict)
    success_metrics: list[str] = Field(default_factory=list)

    @field_validator("primary_platform")
    @classmethod
    def _platform(cls, value: str) -> str:
        if value not in PLATFORMS:
            raise ValueError(f"未知平台：{value}")
        return value

    @field_validator("market")
    @classmethod
    def _market(cls, value: str | None) -> str | None:
        if value is not None and value not in MARKETS:
            raise ValueError(f"未知市场：{value}")
        return value

    @field_validator("buyer_type")
    @classmethod
    def _buyer_type(cls, value: str | None) -> str | None:
        if value is not None and value not in BUYER_TYPES:
            raise ValueError(f"未知买家类型：{value}")
        return value


class ProjectPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    objective: str | None = None
    primary_platform: str | None = None
    market: str | None = None
    locale: str | None = None
    buyer_type: str | None = None
    target_audience: dict[str, Any] | None = None
    start_date: date | None = None
    end_date: date | None = None
    cadence: dict[str, Any] | None = None
    success_metrics: list[str] | None = None

    @field_validator("primary_platform")
    @classmethod
    def _platform(cls, value: str | None) -> str | None:
        if value is not None and value not in PLATFORMS:
            raise ValueError(f"未知平台：{value}")
        return value

    @field_validator("market")
    @classmethod
    def _market(cls, value: str | None) -> str | None:
        if value is not None and value not in MARKETS:
            raise ValueError(f"未知市场：{value}")
        return value

    @field_validator("buyer_type")
    @classmethod
    def _buyer_type(cls, value: str | None) -> str | None:
        if value is not None and value not in BUYER_TYPES:
            raise ValueError(f"未知买家类型：{value}")
        return value


class ProjectStatusIn(BaseModel):
    status: str


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    brand_id: uuid.UUID
    name: str
    description: str | None
    objective: str
    primary_platform: str
    market: str | None
    locale: str | None
    buyer_type: str | None
    target_audience: dict[str, Any]
    start_date: date | None
    end_date: date | None
    cadence: dict[str, Any]
    success_metrics: list[str]
    status: str
    created_at: datetime


class StrategyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    version: int
    strategy_json: dict[str, Any]
    summary: str | None
    checks: dict[str, Any]
    sources: list[dict[str, Any]]
    status: str
    source: str
    task_id: uuid.UUID | None
    plan_id: uuid.UUID | None
    revision: int
    created_at: datetime
    approved_at: datetime | None


class StrategyUpdate(BaseModel):
    strategy_json: dict[str, Any]
    # Optimistic concurrency: send the revision you last saw. Omit to opt out
    # (backwards compatible with clients that do not track it yet).
    expected_revision: int | None = Field(default=None, ge=0)


class ApproveIn(BaseModel):
    override_reason: str | None = Field(default=None, max_length=500)


class PillarOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    name: str
    description: str
    objective: str
    objective_code: str = "other"
    target_audience: str
    formats: list[str]
    priority: int
    status: str


class PillarCreate(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    name: str | None = Field(default=None, max_length=160)
    description: str = ""
    objective: str = "awareness"
    target_audience: str = ""
    formats: list[str] = Field(default_factory=list)
    priority: int = 0


class PillarPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    objective: str | None = None
    target_audience: str | None = None
    formats: list[str] | None = None
    priority: int | None = None
    status: str | None = None


class ProjectDetailOut(BaseModel):
    project: ProjectOut
    brand_name: str
    brand_dna_version: int | None
    current_strategy: StrategyOut | None
    latest_strategy: StrategyOut | None
    strategies_count: int
    pillars_count: int


class GenerateStrategyIn(BaseModel):
    instruction: str | None = Field(default=None, max_length=2000)
    via_plan: bool = True


class NodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    label: str
    agent_key: str
    task_type: str
    depends_on: list[str]
    status: str
    task_id: uuid.UUID | None
    error_message: str | None
    skipped_reason: str | None
    output_json: dict[str, Any] | None


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    plan_id: uuid.UUID | None
    approval_type: str
    title: str
    detail: dict[str, Any]
    status: str
    note: str | None
    decided_at: datetime | None
    created_at: datetime


class PlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None
    workflow_key: str
    workflow_template_id: uuid.UUID | None
    workflow_template_sha256: str | None
    title: str
    objective: str
    status: str
    summary: str | None
    conflicts: list[dict[str, Any]]
    warnings: list[str]
    created_at: datetime
    finished_at: datetime | None
    auto_revision_at: datetime | None = None


class WorkflowTemplateOut(BaseModel):
    id: uuid.UUID
    workflow_key: str
    version: int
    content_sha256: str
    source: str


class LoopSummaryOut(BaseModel):
    enabled: bool
    stage: str
    round: int
    max_rounds: int
    awaiting_decision: bool
    last_verdict: str | None
    automatic_revision: bool = False
    stop_reason: str | None


class RevisionSuggestionOut(BaseModel):
    eligible: bool
    verdict: str
    rounds_used: int
    max_rounds: int
    next_round: int | None
    reason: str
    content_id: str | None
    content_status: str | None
    latest_revision_node: str | None
    latest_revision_node_id: str | None
    loop: LoopSummaryOut | None = None


class RevisionRequestIn(BaseModel):
    note: str | None = Field(default=None, max_length=1000)
    # Explicit, human confirmation that the *current audited draft* may be revised
    # once without another click. Required for the automatic one-round mode.
    auto_revise: bool = False


class PlanDetailOut(BaseModel):
    plan: PlanOut
    nodes: list[NodeOut]
    approvals: list[ApprovalOut]
    workflow_template: WorkflowTemplateOut | None = None
    revision_suggestion: RevisionSuggestionOut | None = None
