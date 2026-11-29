"""Metrics intake, analytics and insights (Phase 8)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, File, UploadFile, status

from app.api.envelopes import Page
from app.core.dependencies import DbSession, WsCtx
from app.core.errors import Conflict
from app.domains.insights import service
from app.domains.insights.schemas import (
    InsightIn,
    InsightOut,
    MetricOut,
    MetricsCommitIn,
)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["insights"])


@router.get("/metrics", response_model=Page[MetricOut])
def list_metrics(db: DbSession, ctx: WsCtx, project_id: uuid.UUID | None = None, platform: str | None = None) -> Page[MetricOut]:
    items = service.list_metrics(db, ctx.workspace.id, project_id=project_id, platform=platform)
    return Page(items=[MetricOut.model_validate(m) for m in items], total=len(items))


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
def analytics(db: DbSession, ctx: WsCtx, project_id: uuid.UUID | None = None) -> dict[str, Any]:
    return service.analytics(db, ctx.workspace.id, project_id=project_id)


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
    db: DbSession, ctx: WsCtx, project_id: uuid.UUID | None = None, status_filter: str | None = None
) -> Page[InsightOut]:
    items = service.list_insights(db, ctx.workspace.id, project_id=project_id, status=status_filter)
    return Page(items=[InsightOut.model_validate(i) for i in items], total=len(items))


@router.post("/insights/{insight_id}/status", response_model=InsightOut)
def change_status(insight_id: uuid.UUID, payload: InsightIn, db: DbSession, ctx: WsCtx) -> InsightOut:
    """Accept / dismiss / apply — a human decision, never the model's own."""
    ctx.require("editor")
    item = service.change_insight_status(
        db, workspace_id=ctx.workspace.id, insight_id=insight_id, user_id=ctx.user.id, status=payload.status
    )
    return InsightOut.model_validate(item)
