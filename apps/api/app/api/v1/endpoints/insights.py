"""Metrics intake, analytics and insights (Phase 8)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter, Depends, File, UploadFile, status

from app.api.envelopes import Page
from app.api.pagination import Pagination, pagination
from app.core.dependencies import DbSession, WsCtx
from app.core.errors import Conflict, ValidationFailed
from app.domains.insights import service
from app.domains.insights.schemas import (
    InsightCreate,
    InsightIn,
    InsightOut,
    InsightPatch,
    ManualMetricIn,
    ManualMetricOut,
    MetricOut,
    MetricsCommitIn,
)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["insights"])


@router.get("/metrics", response_model=Page[MetricOut])
def list_metrics(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    project_id: uuid.UUID | None = None,
    platform: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Page[MetricOut]:
    filters = {"project_id": project_id, "platform": platform, "date_from": date_from, "date_to": date_to}
    items = service.list_metrics(db, ctx.workspace.id, **filters, limit=page.limit, offset=page.offset)
    total = service.count_metrics(db, ctx.workspace.id, **filters)
    return Page(items=[MetricOut.model_validate(m) for m in items], total=total, next_cursor=page.next_cursor(total))


@router.post("/metrics/manual", response_model=ManualMetricOut, status_code=status.HTTP_201_CREATED)
def record_manual_metric(payload: ManualMetricIn, db: DbSession, ctx: WsCtx) -> ManualMetricOut:
    """One post-level hand entry. Same post + date + platform replaces the prior manual row."""
    ctx.require("editor")
    if not payload.has_values():
        raise ValidationFailed("至少填写一项指标")
    metric, effect = service.record_manual_metric(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        publishing_record_id=payload.publishing_record_id,
        project_id=payload.project_id,
        platform=payload.platform,
        metric_date=payload.metric_date,
        values=payload.model_dump(
            include={"views", "likes", "comments", "shares", "followers_gained", "completion_rate", "avg_watch_seconds"},
            exclude_none=True,
        ),
        notes=payload.notes,
        captured_at=datetime.now(UTC),
    )
    return ManualMetricOut(metric=MetricOut.model_validate(metric), effect=effect)


@router.post("/metrics/import-preview")
async def import_preview(db: DbSession, ctx: WsCtx, file: UploadFile = File(...)) -> dict[str, Any]:
    """Parse an export WITHOUT writing. The operator confirms the numbers first."""
    ctx.require("editor")
    content = await file.read()
    if not content:
        raise Conflict("文件为空")
    if len(content) > 5 * 1024 * 1024:
        raise Conflict("文件过大（上限 5MB）")
    return service.import_preview(content, file.filename or "upload.xlsx")


@router.post("/metrics/commit", response_model=dict)
def commit_metrics(payload: MetricsCommitIn, db: DbSession, ctx: WsCtx) -> dict[str, Any]:
    ctx.require("editor")
    return service.commit_metrics(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        project_id=payload.project_id,
        platform=payload.platform,
        rows=[r.model_dump() for r in payload.rows],
        source=payload.source,
        captured_at=datetime.now(UTC),
    )


@router.get("/analytics")
def analytics(
    db: DbSession,
    ctx: WsCtx,
    project_id: uuid.UUID | None = None,
    platform: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, Any]:
    return service.analytics(db, ctx.workspace.id, project_id=project_id, platform=platform, date_from=date_from, date_to=date_to)


@router.get("/analytics/overview")
def analytics_overview(
    db: DbSession,
    ctx: WsCtx,
    project_id: uuid.UUID | None = None,
    platform: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, Any]:
    """Aggregates + published posts under the same filters. No synthesised trend lines."""
    data = service.analytics(db, ctx.workspace.id, project_id=project_id, platform=platform, date_from=date_from, date_to=date_to)
    posts = service.published_contents(
        db, ctx.workspace.id, project_id=project_id, platform=platform, date_from=date_from, date_to=date_to
    )
    data["published_contents"] = posts
    return data


@router.post("/projects/{project_id}/growth-review", status_code=status.HTTP_201_CREATED)
def create_growth_review(project_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Any:
    ctx.require("editor")
    data = service.analytics(db, ctx.workspace.id, project_id=project_id)
    if not data["metric_ids"]:
        raise Conflict("还没有指标数据：先导入平台导出，再做增长复盘")
    from app.domains.orchestration import engine

    plan = engine.create_plan(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        workflow_key="growth_review",
        objective=f"基于 {len(data['metric_ids'])} 条真实指标做一次增长复盘。",
        project_id=project_id,
        title="增长复盘",
    )
    from app.api.v1.endpoints.projects import _plan_detail

    return _plan_detail(db, ctx.workspace.id, plan.id)


@router.get("/insights", response_model=Page[InsightOut])
def list_insights(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    project_id: uuid.UUID | None = None,
    status_filter: str | None = None,
) -> Page[InsightOut]:
    items = service.list_insights(
        db, ctx.workspace.id, project_id=project_id, status=status_filter, limit=page.limit, offset=page.offset
    )
    total = service.count_insights(db, ctx.workspace.id, project_id=project_id, status=status_filter)
    return Page(items=[InsightOut.model_validate(i) for i in items], total=total, next_cursor=page.next_cursor(total))


@router.post("/insights", response_model=InsightOut, status_code=status.HTTP_201_CREATED)
def create_insight(payload: InsightCreate, db: DbSession, ctx: WsCtx) -> InsightOut:
    """Record an observation with its evidence. It starts as `new`; humans decide its status."""
    ctx.require("editor")
    item = service.save_insight(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        project_id=payload.project_id,
        content_id=payload.content_id,
        payload=payload.model_dump(exclude={"project_id", "content_id", "source_metrics_ids"}),
        source_metrics_ids=payload.source_metrics_ids,
    )
    return InsightOut.model_validate(item)


@router.patch("/insights/{insight_id}", response_model=InsightOut)
def edit_insight(insight_id: uuid.UUID, payload: InsightPatch, db: DbSession, ctx: WsCtx) -> InsightOut:
    """Correct the proposal's wording/evidence. Status changes use the dedicated endpoint."""
    ctx.require("editor")
    item = service.patch_insight(
        db,
        workspace_id=ctx.workspace.id,
        insight_id=insight_id,
        user_id=ctx.user.id,
        patch=payload.model_dump(exclude_unset=True, exclude_none=True),
    )
    return InsightOut.model_validate(item)


@router.post("/insights/{insight_id}/status", response_model=InsightOut)
def change_status(insight_id: uuid.UUID, payload: InsightIn, db: DbSession, ctx: WsCtx) -> InsightOut:
    """Accept / dismiss / apply — a human decision, never the model's own."""
    ctx.require("editor")
    item = service.change_insight_status(
        db, workspace_id=ctx.workspace.id, insight_id=insight_id, user_id=ctx.user.id, status=payload.status
    )
    return InsightOut.model_validate(item)
