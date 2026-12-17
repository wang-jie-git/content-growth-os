"""Turn a calendar proposal into calendar entries — one item at a time, on request.

A proposal is not a commitment (``CalendarItemDraft.is_proposal`` is always true). This
module only ever creates rows for the exact item indexes an operator ticked, and never
invents a content id: a proposal's theme becomes a new draft whose publish date is the
suggested day, so nothing silently overwrites existing work.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, ValidationFailed
from app.domains.ai_runtime.models import AgentTask
from app.domains.content.models import Content
from app.domains.projects.models import ContentProject

# Proposal content_type -> Content.content_type (the DB check constraint is narrower).
CONTENT_TYPE_MAP = {
    "short_video": "short_video",
    "image_text": "carousel",
    "carousel": "carousel",
    "long_post": "article",
    "article": "article",
}

def list_proposals(db: Session, workspace_id: uuid.UUID, *, limit: int = 20) -> list[dict[str, Any]]:
    """Succeeded calendar plans, newest first, with what each item already became."""
    tasks = list(
        db.execute(
            select(AgentTask)
            .where(
                AgentTask.workspace_id == workspace_id,
                AgentTask.artifact_type == "calendar_plan_proposal",
                AgentTask.status == "succeeded",
            )
            .order_by(AgentTask.created_at.desc())
            .limit(limit)
        ).scalars()
    )
    out: list[dict[str, Any]] = []
    for task in tasks:
        output = task.output_json or {}
        items = output.get("items") or []
        applied = _applied_titles(db, workspace_id, task.id)
        out.append(
            {
                "task_id": str(task.id),
                "created_at": task.created_at.isoformat() if task.created_at else None,
                "cadence": output.get("cadence"),
                "conflicts": output.get("conflicts") or [],
                "missing_information": output.get("missing_information") or [],
                "items": [
                    {
                        **item,
                        "index": index,
                        "already_applied": (item.get("theme") or "").strip() in applied,
                    }
                    for index, item in enumerate(items)
                    if isinstance(item, dict)
                ],
            }
        )
    return out

def _applied_titles(db: Session, workspace_id: uuid.UUID, task_id: uuid.UUID) -> set[str]:
    rows = db.execute(
        select(Content.title).where(
            Content.workspace_id == workspace_id, Content.source_task_id == task_id
        )
    ).scalars()
    return {(t or "").strip() for t in rows}

def apply_items(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    task_id: uuid.UUID,
    project_id: uuid.UUID,
    indexes: list[int],
    user_id: uuid.UUID,
) -> list[Content]:
    """Create a draft for each ticked proposal item. Nothing else is touched."""
    if not indexes:
        raise ValidationFailed("至少选择一条要加入日历的提案")
    task = db.get(AgentTask, task_id)
    if task is None or task.workspace_id != workspace_id or task.artifact_type != "calendar_plan_proposal":
        raise ValidationFailed("提案不存在")
    if task.status != "succeeded":
        raise Conflict("只有已完成的提案可以加入日历", details={"status": task.status})
    project = db.get(ContentProject, project_id)
    if project is None or project.workspace_id != workspace_id:
        raise ValidationFailed("项目不存在")

    items = (task.output_json or {}).get("items") or []
    existing = _applied_titles(db, workspace_id, task_id)
    created: list[Content] = []
    for index in indexes:
        if not isinstance(index, int) or not 0 <= index < len(items):
            raise ValidationFailed(f"提案序号越界：{index}")
        item = items[index]
        if not isinstance(item, dict):
            raise ValidationFailed(f"提案序号 {index} 结构异常")
        theme = (item.get("theme") or "").strip()
        if not theme:
            raise ValidationFailed(f"提案序号 {index} 没有主题，无法落库")
        if theme in existing:
            continue  # already applied: re-clicking the same item must not duplicate it
        raw_type = (item.get("content_type") or "short_video").strip()
        content_type = CONTENT_TYPE_MAP.get(raw_type)
        if content_type is None:
            raise ValidationFailed(f"提案序号 {index} 的内容类型未知：{raw_type}")

        content = Content(
            workspace_id=workspace_id,
            project_id=project_id,
            title=theme[:300],
            content_type=content_type,
            platform=project.primary_platform,
            status="draft",
            planned_publish_at=_parse_day(item.get("scheduled_date")),
            source_task_id=task_id,
            created_by=user_id,
        )
        db.add(content)
        created.append(content)
        existing.add(theme)
    if not created:
        raise Conflict("所选提案都已加入过日历，未重复创建")
    db.flush()
    return created

def _parse_day(value: Any) -> datetime | None:
    """Only a real YYYY-MM-DD becomes a date. A vague suggestion stays undated."""
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").replace(hour=10, tzinfo=UTC)
    except ValueError:
        return None
