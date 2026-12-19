"""Production plan service: script → plan, checklist, status."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.domains import audit
from app.domains.content import service as content_service
from app.domains.production import plan as plan_logic
from app.domains.production.models import PLAN_STATUSES, ProductionChecklistItem, ProductionPlan


def get_plan(db: Session, workspace_id: uuid.UUID, content_id: uuid.UUID) -> ProductionPlan:
    plan = db.scalar(
        select(ProductionPlan).where(ProductionPlan.content_id == content_id, ProductionPlan.workspace_id == workspace_id)
    )
    if plan is None:
        raise NotFound("该内容还没有拍摄方案")
    return plan


def checklist(db: Session, plan_id: uuid.UUID) -> list[ProductionChecklistItem]:
    return list(
        db.scalars(
            select(ProductionChecklistItem)
            .where(ProductionChecklistItem.production_plan_id == plan_id)
            .order_by(ProductionChecklistItem.sort_order)
        )
    )


def save_plan(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    content_id: uuid.UUID,
    user_id: uuid.UUID | None,
    plan_json: dict[str, Any],
    source: str = "manual",
) -> ProductionPlan:
    content = content_service.get_content(db, workspace_id, content_id)
    if content.status in ("archived",):
        raise Conflict("已归档内容不能再生成拍摄方案")

    raw = plan_logic.normalize(plan_json)
    normalized = plan_logic.strip_meta(raw)
    existing = db.scalar(
        select(ProductionPlan).where(ProductionPlan.content_id == content_id, ProductionPlan.workspace_id == workspace_id)
    )
    if existing is None:
        plan = ProductionPlan(
            workspace_id=workspace_id,
            content_id=content_id,
            version=1,
            plan_json=normalized,
            status="draft",
            created_by=user_id,
        )
        db.add(plan)
        db.flush()
    else:
        # Blueprint gives content_id UNIQUE: regenerate bumps the version in place.
        plan = existing
        plan.plan_json = normalized
        plan.version += 1

    _rebuild_checklist(db, plan)
    audit.record(
        db,
        workspace_id=workspace_id,
        action="production.plan_saved",
        entity_type="production_plan",
        entity_id=plan.id,
        actor_user_id=user_id,
        metadata={"version": plan.version, "source": source},
    )
    db.commit()
    return plan


def _rebuild_checklist(db: Session, plan: ProductionPlan) -> None:
    for item in checklist(db, plan.id):
        db.delete(item)
    db.flush()
    for index, spec in enumerate(plan_logic.checklist_from(plan.plan_json)):
        db.add(
            ProductionChecklistItem(
                workspace_id=plan.workspace_id,
                production_plan_id=plan.id,
                label=spec["label"][:240],
                details=spec["details"] or None,
                sort_order=index,
            )
        )


def toggle_item(
    db: Session, *, workspace_id: uuid.UUID, item_id: uuid.UUID, done: bool, user_id: uuid.UUID
) -> ProductionChecklistItem:
    item = db.scalar(
        select(ProductionChecklistItem).where(
            ProductionChecklistItem.id == item_id, ProductionChecklistItem.workspace_id == workspace_id
        )
    )
    if item is None:
        raise NotFound("清单项不存在")
    item.is_done = done
    item.completed_at = datetime.now(UTC) if done else None
    audit.record(
        db,
        workspace_id=workspace_id,
        action="production.checklist_toggled",
        entity_type="production_checklist_item",
        entity_id=item.id,
        actor_user_id=user_id,
        metadata={"done": done},
    )
    db.commit()
    return item


def change_status(
    db: Session, *, workspace_id: uuid.UUID, content_id: uuid.UUID, target: str, user_id: uuid.UUID
) -> ProductionPlan:
    if target not in PLAN_STATUSES:
        raise Conflict(f"未知的拍摄方案状态：{target}")
    plan = get_plan(db, workspace_id, content_id)
    content = content_service.get_content(db, workspace_id, content_id)
    report = plan_logic.completeness(
        plan.plan_json,
        script_duration=_script_duration(db, content),
        content_type=content.content_type,
    )
    if target in ("ready", "in_progress", "completed") and report["blockers"]:
        raise Conflict("拍摄方案还不完整", details={"blockers": report["blockers"]})

    plan.status = target
    audit.record(
        db,
        workspace_id=workspace_id,
        action="production.status_changed",
        entity_type="production_plan",
        entity_id=plan.id,
        actor_user_id=user_id,
        metadata={"to": target},
    )
    db.commit()
    return plan


def _script_duration(db: Session, content: Any) -> int:
    version = content_service.current_version(db, content)
    if version is None:
        return 0
    return int((version.content_json or {}).get("target_duration_seconds") or 0)


def plan_context(db: Session, content_id: uuid.UUID, workspace_id: uuid.UUID) -> dict[str, Any]:
    content = content_service.get_content(db, workspace_id, content_id)
    ctx = content_service.script_context(db, content)
    version = content_service.current_version(db, content)
    constraints = ((ctx.get("brand") or {}).get("dna") or {}).get("constraints") or []
    return {
        **ctx,
        "script": version.content_json if version else None,
        "brand_constraints": constraints,
    }
