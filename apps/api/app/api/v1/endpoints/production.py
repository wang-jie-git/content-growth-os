"""Production endpoints (blueprint §7.12 / §7.13)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, status

from app.core.dependencies import DbSession, WsCtx
from app.domains.content import service as content_service
from app.domains.production import plan as plan_logic
from app.domains.production import service
from app.domains.production.schemas import (
    ChecklistItemOut,
    ChecklistToggleIn,
    PlanDetailOut,
    PlanJsonIn,
    PlanOut,
    PlanStatusIn,
    Readiness,
)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["production"])


def _detail(db: Any, workspace_id: uuid.UUID, content_id: uuid.UUID) -> PlanDetailOut:
    plan = service.get_plan(db, workspace_id, content_id)
    content = content_service.get_content(db, workspace_id, content_id)
    version = content_service.current_version(db, content)
    script = version.content_json if version else {}
    script_duration = int(script.get("target_duration_seconds") or 0)
    constraints = ((content_service.script_context(db, content).get("brand") or {}).get("dna") or {}).get("constraints") or []
    report = plan_logic.completeness(plan.plan_json, script_duration=script_duration, content_type=content.content_type)
    report["warnings"] = [
        *plan_logic.corrections_of(plan_logic.normalize({**plan.plan_json, "script_duration": script_duration})),
        *report["warnings"],
    ]
    return PlanDetailOut(
        plan=PlanOut.model_validate(plan),
        checklist=[ChecklistItemOut.model_validate(i) for i in service.checklist(db, plan.id)],
        readiness=Readiness(**report),
        conflicts=plan_logic.constraint_conflicts(plan.plan_json, constraints),
        script_duration=script_duration,
    )


@router.get("/contents/{content_id}/production-plan", response_model=PlanDetailOut)
def get_plan(content_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> PlanDetailOut:
    return _detail(db, ctx.workspace.id, content_id)


@router.put("/contents/{content_id}/production-plan", response_model=PlanDetailOut)
def save_plan(content_id: uuid.UUID, payload: PlanJsonIn, db: DbSession, ctx: WsCtx) -> PlanDetailOut:
    ctx.require("editor")
    service.save_plan(
        db,
        workspace_id=ctx.workspace.id,
        content_id=content_id,
        user_id=ctx.user.id,
        plan_json=payload.model_dump(),
    )
    return _detail(db, ctx.workspace.id, content_id)


@router.post("/contents/{content_id}/production-plan/status", response_model=PlanDetailOut)
def change_status(content_id: uuid.UUID, payload: PlanStatusIn, db: DbSession, ctx: WsCtx) -> PlanDetailOut:
    ctx.require("editor")
    service.change_status(db, workspace_id=ctx.workspace.id, content_id=content_id, target=payload.status, user_id=ctx.user.id)
    return _detail(db, ctx.workspace.id, content_id)


@router.post("/production-checklist/{item_id}/toggle", response_model=ChecklistItemOut)
def toggle_item(item_id: uuid.UUID, payload: ChecklistToggleIn, db: DbSession, ctx: WsCtx) -> ChecklistItemOut:
    ctx.require("editor")
    item = service.toggle_item(db, workspace_id=ctx.workspace.id, item_id=item_id, done=payload.is_done, user_id=ctx.user.id)
    return ChecklistItemOut.model_validate(item)


@router.post("/contents/{content_id}/generate-production-plan", status_code=status.HTTP_201_CREATED)
def generate_plan(content_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Any:
    """Workflow E: one human-approved step from approved script to execution plan."""
    ctx.require("editor")
    content = content_service.get_content(db, ctx.workspace.id, content_id)
    from app.core.errors import Conflict

    if content.status in ("draft",):
        raise Conflict("先用工作流 D 产出脚本并确认，再生成制作方案")
    from app.domains.orchestration import engine

    shape_label = {
        "short_video": "拍摄方案",
        "live_outline": "直播执行方案",
        "carousel": "图文制作方案",
        "article": "文章制作方案",
        "post": "短帖制作方案",
        "other": "制作方案",
    }.get(content.content_type, "制作方案")
    plan = engine.create_plan(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        workflow_key="build_production_plan",
        objective=(
            f"内容ID：{content.id}\n"
            f"目标平台：{content.platform}\n"
            f"内容类型：{content.content_type}\n"
            f"脚本模式：{content.content_type}\n"
            f"为《{content.title}》生成{shape_label}。"
        ),
        project_id=content.project_id,
        content_id=content.id,
        title=f"{shape_label}：{content.title[:40]}",
    )
    from app.api.v1.endpoints.projects import _plan_detail

    return _plan_detail(db, ctx.workspace.id, plan.id)
