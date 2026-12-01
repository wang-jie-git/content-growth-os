"""Public API contracts for Agent versions and offline evaluations."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

EvaluationStatus = Literal["running", "succeeded", "failed"]


class AgentVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_key: str
    task_type: str
    version_label: str
    prompt_version: str
    prompt_sha256: str
    output_schema_name: str
    output_schema_sha256: str
    config_sha256: str
    fingerprint: str
    source: str
    created_at: datetime


class AgentVersionDetail(AgentVersionOut):
    config_json: dict[str, Any]


class EvaluationCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_key: str = Field(min_length=1, max_length=64)
    task_type: str = Field(min_length=1, max_length=64)
    suite_key: str = Field(default="v1/strategy_generate", min_length=1, max_length=80)


class EvaluationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_version_id: uuid.UUID
    agent_key: str
    task_type: str
    suite_key: str
    suite_sha256: str
    rubric_version: str
    runner: str
    provider: str
    model: str
    status: EvaluationStatus
    case_count: int
    passed_count: int
    failed_count: int
    average_score: float | None
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class EvaluationDetail(EvaluationOut):
    case_results: list[dict[str, Any]]


class SuiteOut(BaseModel):
    key: str
    task_type: str
    rubric_version: str


RegressionStatus = Literal["unchanged", "changed", "regressed"]
RegressionCaseStatus = Literal["unchanged", "improved", "regressed", "added", "removed"]
RegressionCheckStatus = Literal["passed", "failed", "added", "removed"]


class RegressionParticipant(BaseModel):
    evaluation_id: uuid.UUID
    agent_version_id: uuid.UUID
    version_label: str
    fingerprint: str
    passed_count: int
    failed_count: int
    case_count: int
    average_score: float | None
    finished_at: datetime | None


class RegressionCheckOut(BaseModel):
    check: str
    baseline_status: RegressionCheckStatus | None
    candidate_status: RegressionCheckStatus | None


class RegressionCaseOut(BaseModel):
    case_key: str
    status: RegressionCaseStatus
    baseline_passed: bool | None
    candidate_passed: bool | None
    baseline_score: float | None
    candidate_score: float | None
    score_delta: float | None
    checks: list[RegressionCheckOut]


class RegressionComparisonOut(BaseModel):
    agent_key: str
    task_type: str
    suite_key: str
    suite_sha256: str
    rubric_version: str
    status: RegressionStatus
    baseline: RegressionParticipant
    candidate: RegressionParticipant
    passed_delta: int
    failed_delta: int
    average_score_delta: float | None
    cases: list[RegressionCaseOut]
