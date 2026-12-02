"""Agent feedback API (V1.1 Phase 3 backend only).

Feedback records human judgement about a completed AI task. It is explanatory evidence,
not training data, an evaluation score, a content approval, or a prompt update trigger.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from app.api.pagination import Pagination, pagination
from app.core.dependencies import DbSession, WsCtx
from app.domains.feedback import service
from app.domains.feedback.schemas import (
    CitationFeedbackCreateIn,
    CitationFeedbackOut,
    CitationSummaryOut,
    FeedbackCreateIn,
    FeedbackOut,
    FeedbackSummaryOut,
)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["agent-feedback"])


@router.put("/ai-tasks/{task_id}/feedback", response_model=FeedbackOut)
def upsert_feedback(task_id: uuid.UUID, payload: FeedbackCreateIn, db: DbSession, ctx: WsCtx) -> FeedbackOut:
    ctx.require("editor")
    row = service.upsert_feedback(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        task_id=task_id,
        data=payload,
    )
    return FeedbackOut.model_validate(row)


@router.get("/ai-tasks/{task_id}/feedback", response_model=list[FeedbackOut])
def list_task_feedback(task_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> list[FeedbackOut]:
    return [
        FeedbackOut.model_validate(row)
        for row in service.list_task_feedback(db, ctx.workspace.id, task_id)
    ]


@router.get("/agent-feedback/summary", response_model=FeedbackSummaryOut)
def summarize_feedback(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    agent_key: str | None = None,
    agent_version_id: uuid.UUID | None = Query(default=None),
) -> FeedbackSummaryOut:
    items, total = service.summarize_feedback(
        db,
        ctx.workspace.id,
        agent_key=agent_key,
        agent_version_id=agent_version_id,
        has_version_filter=agent_version_id is not None,
        limit=page.limit,
        offset=page.offset,
    )
    return FeedbackSummaryOut(items=items, total=total, next_cursor=page.next_cursor(total))



@router.put("/ai-tasks/{task_id}/citation-feedback", response_model=CitationFeedbackOut)
def upsert_citation_feedback(
    task_id: uuid.UUID,
    payload: CitationFeedbackCreateIn,
    db: DbSession,
    ctx: WsCtx,
) -> CitationFeedbackOut:
    ctx.require("editor")
    row = service.upsert_citation_feedback(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        task_id=task_id,
        data=payload,
    )
    return CitationFeedbackOut.model_validate(row)


@router.get("/ai-tasks/{task_id}/citation-feedback", response_model=list[CitationFeedbackOut])
def list_task_citation_feedback(task_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> list[CitationFeedbackOut]:
    return [
        CitationFeedbackOut.model_validate(row)
        for row in service.list_citation_feedback(db, ctx.workspace.id, task_id)
    ]


@router.get("/agent-citation-feedback/summary", response_model=CitationSummaryOut)
def summarize_citation_feedback(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
) -> CitationSummaryOut:
    items, total = service.summarize_citation_feedback(
        db,
        ctx.workspace.id,
        limit=page.limit,
        offset=page.offset,
    )
    return CitationSummaryOut(items=items, total=total, next_cursor=page.next_cursor(total))
