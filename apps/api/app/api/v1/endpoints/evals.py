"""Agent version + offline evaluation API (V1.1 Phase 1).

Evaluation creation runs inline against a checked-in suite and the mock provider. It is
a reproducible regression baseline, not a live model-quality claim and not an approval.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status

from app.api.envelopes import Page
from app.api.pagination import Pagination, pagination
from app.core.dependencies import DbSession, WsCtx
from app.domains.evals import service
from app.domains.evals.schemas import (
    AgentVersionDetail,
    AgentVersionOut,
    EvaluationCreateIn,
    EvaluationDetail,
    EvaluationOut,
    RegressionComparisonOut,
    SuiteOut,
)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["agent-evaluations"])


@router.get("/agent-evaluation-suites", response_model=Page[SuiteOut])
def list_suites() -> Page[SuiteOut]:
    rows = service.list_available_suites()
    return Page(items=[SuiteOut.model_validate(r) for r in rows], total=len(rows))


@router.get("/agent-versions", response_model=Page[AgentVersionOut])
def list_versions(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    agent_key: str | None = None,
    task_type: str | None = None,
) -> Page[AgentVersionOut]:
    items, total = service.list_versions(
        db,
        ctx.workspace.id,
        agent_key=agent_key,
        task_type=task_type,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(items=[AgentVersionOut.model_validate(v) for v in items], total=total, next_cursor=page.next_cursor(total))


@router.get("/agent-versions/{version_id}", response_model=AgentVersionDetail)
def get_version(version_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> AgentVersionDetail:
    return AgentVersionDetail.model_validate(service.get_version(db, ctx.workspace.id, version_id))


@router.post("/agent-evaluations", response_model=EvaluationDetail, status_code=status.HTTP_201_CREATED)
def create_evaluation(payload: EvaluationCreateIn, db: DbSession, ctx: WsCtx) -> EvaluationDetail:
    ctx.require("editor")
    evaluation = service.execute_evaluation(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        agent_key=payload.agent_key,
        task_type=payload.task_type,
        suite_key=payload.suite_key,
    )
    return EvaluationDetail.model_validate(evaluation)


@router.get("/agent-evaluations", response_model=Page[EvaluationOut])
def list_evaluations(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    agent_key: str | None = None,
    task_type: str | None = None,
    agent_version_id: uuid.UUID | None = None,
    status_filter: str | None = Query(default=None, alias="status", pattern="^(running|succeeded|failed)$"),
) -> Page[EvaluationOut]:
    items, total = service.list_evaluations(
        db,
        ctx.workspace.id,
        agent_key=agent_key,
        task_type=task_type,
        agent_version_id=agent_version_id,
        status=status_filter,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(items=[EvaluationOut.model_validate(e) for e in items], total=total, next_cursor=page.next_cursor(total))


@router.get("/agent-evaluations/{evaluation_id}", response_model=EvaluationDetail)
def get_evaluation(evaluation_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> EvaluationDetail:
    return EvaluationDetail.model_validate(service.get_evaluation(db, ctx.workspace.id, evaluation_id))



@router.get(
    "/agent-evaluations/{baseline_id}/compare/{candidate_id}",
    response_model=RegressionComparisonOut,
)
def compare_evaluations(baseline_id: uuid.UUID, candidate_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> RegressionComparisonOut:
    """Round 7: read-only regression evidence, not a promotion or deployment gate."""
    return RegressionComparisonOut.model_validate(
        service.compare_evaluations(db, ctx.workspace.id, baseline_id, candidate_id)
    )
