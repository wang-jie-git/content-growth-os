"""Version-scoped content review API (blueprint §7.19, §6.6)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.pagination import Pagination, pagination
from app.core.dependencies import DbSession, WsCtx
from app.core.errors import Conflict
from app.domains.content import service as content_service
from app.domains.reviews import service
from app.domains.reviews.schemas import ReviewCreateIn, ReviewListOut, ReviewOut, ReviewSummaryOut

router = APIRouter(prefix="/workspaces/{workspace_id}/contents/{content_id}", tags=["reviews"])


def _summary(db: Session, workspace_id: uuid.UUID, content_id: uuid.UUID) -> ReviewSummaryOut:
    content = content_service.get_content(db, workspace_id, content_id)
    check = service.approval_check(db, workspace_id, content)
    latest = check["latest"]
    return ReviewSummaryOut(
        current_version_id=content.current_version_id,
        latest=ReviewOut.model_validate(latest) if latest is not None else None,
        approval_ready=bool(check["approval_ready"]),
        approval_blockers=list(check["approval_blockers"]),
    )


@router.get("/reviews", response_model=ReviewListOut)
def list_reviews(
    content_id: uuid.UUID,
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    decision: str | None = None,
    version_id: uuid.UUID | None = None,
) -> ReviewListOut:
    content_service.get_content(db, ctx.workspace.id, content_id)
    items = service.list_reviews(
        db,
        ctx.workspace.id,
        content_id,
        decision=decision,
        version_id=version_id,
        limit=page.limit,
        offset=page.offset,
    )
    total = service.count_reviews(db, ctx.workspace.id, content_id, decision=decision, version_id=version_id)
    return ReviewListOut(
        items=[ReviewOut.model_validate(r) for r in items],
        total=total,
        next_cursor=page.next_cursor(total),
        summary=_summary(db, ctx.workspace.id, content_id),
    )


@router.post("/reviews", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
def create_review(content_id: uuid.UUID, payload: ReviewCreateIn, db: DbSession, ctx: WsCtx) -> ReviewOut:
    """Record a human review. Decisions do not mutate content status by themselves."""
    ctx.require("editor")
    review = service.create_human_review(
        db,
        workspace_id=ctx.workspace.id,
        content_id=content_id,
        user_id=ctx.user.id,
        decision=payload.decision,
        review_type=payload.review_type,
        version_id=payload.version_id,
        score=payload.score,
        findings=payload.findings,
        notes=payload.notes,
    )
    return ReviewOut.model_validate(review)


@router.post("/script-review", status_code=status.HTTP_201_CREATED)
def request_script_review(content_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Any:
    """Queue ``content_auditor`` against the current version (proposal only).

    The plan still needs human approval before the model runs; a completed audit is
    attached as a review record but never changes the content status itself.
    """
    ctx.require("editor")
    content = content_service.get_content(db, ctx.workspace.id, content_id)
    version = content_service.current_version(db, content)
    if version is None:
        raise Conflict("内容还没有脚本版本，无法审核", details={"content_id": str(content.id)})
    from app.domains.orchestration import engine

    plan = engine.create_plan(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        workflow_key="review_script",
        objective=f"内容ID：{content.id}\n审核《{content.title}》的 v{version.version} 脚本。",
        project_id=content.project_id,
        title=f"脚本质检：{content.title[:40]}",
    )
    from app.api.v1.endpoints.projects import _plan_detail

    return _plan_detail(db, ctx.workspace.id, plan.id)
