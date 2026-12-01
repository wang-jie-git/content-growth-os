"""Controlled AI Director proposals (ADR-0013).

The Director chooses among registered workflows; it never invents topology. A proposal
is a normal ``awaiting_approval`` plan, so approval, execution and cancellation keep
using the existing plan gates and audit trail.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.domains import audit
from app.domains.content import service as content_service
from app.domains.orchestration import engine
from app.domains.orchestration.models import AgentTaskPlan
from app.domains.projects import service as project_service

DirectorAction = Literal[
    "strategy",
    "topics",
    "script",
    "production",
    "growth_review",
    "diagnose",
    "knowledge",
    "script_review",
    "script_revision_loop",
    "audience",
    "calendar",
    "experiment",
    "experiment_review",
    "visual",
    "repurpose",
    "platform_format",
    "community",
    "quality_audit",
]


@dataclass(frozen=True)
class ActionSpec:
    workflow_key: str
    needs_project: bool = True
    needs_content: bool = False


ACTIONS: dict[str, ActionSpec] = {
    "strategy": ActionSpec("build_strategy"),
    "topics": ActionSpec("generate_topics"),
    "script": ActionSpec("write_script"),
    "production": ActionSpec("build_production_plan"),
    "growth_review": ActionSpec("growth_review"),
    "diagnose": ActionSpec("diagnose"),
    "knowledge": ActionSpec("extract_knowledge"),
    "script_review": ActionSpec("script_revision", needs_content=True),
    "script_revision_loop": ActionSpec("script_revision_loop", needs_content=True),
    "audience": ActionSpec("audience_insight"),
    "calendar": ActionSpec("plan_content_calendar"),
    "experiment": ActionSpec("plan_growth_experiment"),
    "experiment_review": ActionSpec("review_growth_experiment"),
    "visual": ActionSpec("visual_direction", needs_content=True),
    "repurpose": ActionSpec("repurpose_content", needs_content=True),
    "platform_format": ActionSpec("platform_format", needs_content=True),
    "community": ActionSpec("community_insight"),
    "quality_audit": ActionSpec("ai_quality_audit"),
}

CONTENT_ACTION_LABELS = {
    "script_review": "脚本审核",
    "script_revision_loop": "有界返修循环",
    "visual": "视觉分镜",
    "repurpose": "内容改编",
    "platform_format": "平台格式与发布检查",
}


def create_proposal(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    action: str,
    objective: str,
    project_id: uuid.UUID | None = None,
    content_id: uuid.UUID | None = None,
) -> AgentTaskPlan:
    spec = ACTIONS.get(action)
    if spec is None:
        raise ValidationFailed("不支持的动作", details={"allowed_actions": sorted(ACTIONS)})
    if spec.needs_project and project_id is None:
        raise ValidationFailed("该动作需要指定项目", details={"action": action})
    project = project_service.get_project(db, workspace_id, project_id) if project_id else None
    if project is not None and project.status == "archived":
        raise Conflict("项目已归档，不能创建计划")
    if not spec.needs_content:
        if content_id is not None:
            raise ValidationFailed("该动作不接受内容引用", details={"action": action})
        plan = engine.create_plan(
            db,
            workspace_id=workspace_id,
            user_id=user_id,
            workflow_key=spec.workflow_key,
            objective=objective,
            project_id=project_id,
            title=f"{project.name if project else '内容'} · {action}",
        )
    else:
        if content_id is None:
            raise ValidationFailed("该动作需要指定内容", details={"action": action})
        content = content_service.get_content(db, workspace_id, content_id)
        if content.project_id != project_id:
            raise NotFound("内容不属于指定项目")
        plan = engine.create_plan(
            db,
            workspace_id=workspace_id,
            user_id=user_id,
            workflow_key=spec.workflow_key,
            objective=objective,
            project_id=project_id,
            title=f"{project.name} · {CONTENT_ACTION_LABELS.get(action, action)}",
            content_id=content.id,
        )
    audit.record(
        db,
        workspace_id=workspace_id,
        action="director.proposal_created",
        entity_type="agent_task_plan",
        entity_id=plan.id,
        actor_user_id=user_id,
        metadata={"action": action, "workflow": spec.workflow_key, "project_id": str(project_id) if project_id else None},
    )
    db.commit()
    return plan


def proposals(db: Session, workspace_id: uuid.UUID, *, limit: int = 20, offset: int = 0) -> list[AgentTaskPlan]:
    return list(
        db.scalars(
            select(AgentTaskPlan)
            .where(AgentTaskPlan.workspace_id == workspace_id)
            .order_by(AgentTaskPlan.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    )


def count_proposals(db: Session, workspace_id: uuid.UUID) -> int:
    return int(db.scalar(select(func.count()).select_from(AgentTaskPlan).where(AgentTaskPlan.workspace_id == workspace_id)) or 0)
