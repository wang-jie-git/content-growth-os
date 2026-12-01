"""Task service: creation (allowlist + idempotency), dispatch, retry, cancel, reads."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, select, text
from sqlalchemy.orm import Session

from app.ai.agent_registry import AGENTS, schema_for_task_type
from app.core.config import get_settings
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.domains.ai_runtime.models import (
    AgentEvent,
    AgentTask,
    AgentTaskRun,
    AgentToolRun,
    AgentUsageRecord,
)
from app.workflows.definitions import TASK_FAILED, TASK_QUEUED, TASK_TERMINAL
from app.workflows.engine import transition

MAX_INPUT_CHARS = 8000


def create_task(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    task_type: str,
    input_json: dict[str, Any],
    idempotency_key: str | None,
    project_id: uuid.UUID | None = None,
    subject_type: str = "none",
    subject_id: uuid.UUID | None = None,
) -> AgentTask:
    resolved = schema_for_task_type(task_type)
    if resolved is None:
        raise ValidationFailed(
            f"任务类型 {task_type} 不在允许名单内",
            details={"allowed": sorted({t for a in AGENTS.values() for t in a.task_types})},
        )
    agent, _schema = resolved
    if not agent_is_enabled(db, workspace_id, agent.key):
        raise ValidationFailed(f"Agent {agent.key} 当前未启用")

    instruction = str(input_json.get("instruction", ""))
    if len(instruction) > MAX_INPUT_CHARS:
        raise ValidationFailed(f"instruction 超长（上限 {MAX_INPUT_CHARS} 字符）")

    if idempotency_key:
        existing = db.scalar(
            select(AgentTask).where(AgentTask.workspace_id == workspace_id, AgentTask.idempotency_key == idempotency_key)
        )
        if existing is not None:
            return existing
        # Serialise concurrent creators on this key. The unique index below is the real
        # guarantee; this advisory lock turns a race into a wait instead of an error.
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
            {"k": f"agent_task:{workspace_id}:{idempotency_key}"},
        )
        existing = db.scalar(
            select(AgentTask).where(AgentTask.workspace_id == workspace_id, AgentTask.idempotency_key == idempotency_key)
        )
        if existing is not None:
            return existing

    settings = get_settings()
    from app.domains.identity.ai_budget import evaluate as evaluate_budget
    from app.domains.identity.models import Workspace

    budget_workspace = db.get(Workspace, workspace_id)
    if budget_workspace is None:
        raise ValidationFailed("工作区不存在")
    budget_decision = evaluate_budget(
        db,
        budget_workspace,
        agent_key=agent.key,
        requested_tier=input_json.get("model_tier"),
        settings=settings,
    )
    if not budget_decision.allowed:
        from app.core.errors import BudgetExceeded

        raise BudgetExceeded(budget_decision.message, details=budget_decision.details)

    tier = input_json.get("model_tier")
    if tier is not None:
        from app.domains.identity.model_routing import resolve_routing

        if str(tier) not in resolve_routing(budget_workspace, settings).models:
            raise ValidationFailed(f"未知的模型层级：{tier}")
    task = AgentTask(
        workspace_id=workspace_id,
        project_id=project_id,
        subject_type=subject_type,
        subject_id=subject_id,
        task_type=task_type,
        agent_key=agent.key,
        agent_version=agent.version,
        prompt_version=agent.prompt_version,
        status=TASK_QUEUED,
        idempotency_key=idempotency_key,
        input_json=input_json,
        artifact_type=agent.artifact_type,
        max_attempts=min(agent.max_retries, settings.max_retries_per_task) + 1,
        created_by=user_id,
    )
    db.add(task)
    db.flush()
    db.add(
        AgentEvent(
            workspace_id=workspace_id,
            task_id=task.id,
            event_type="task.queued",
            payload={"task_type": task_type, "agent_key": agent.key},
        )
    )
    db.commit()
    return task


def dispatch(task: AgentTask) -> None:
    """Hand the task to the configured executor. Import is late to avoid cycles."""
    settings = get_settings()
    if settings.task_execution == "celery":
        from app.tasks.jobs import run_agent_task

        run_agent_task.delay(str(task.id))
        return
    from app.ai.orchestration.runner import TaskRunner
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        TaskRunner(db).execute(task.id)
    finally:
        db.close()


def agent_is_enabled(db: Session, workspace_id: uuid.UUID, agent_key: str) -> bool:
    """Registered is not the same as enabled.

    A workspace may keep an Agent out of use. Missing DB definitions default to enabled
    so upgrades remain backwards compatible; an explicit ``enabled=false`` rows wins.
    """
    if agent_key not in AGENTS:
        return False
    from app.domains.ai_runtime.models import AgentDefinition

    definition = db.scalar(
        select(AgentDefinition).where(AgentDefinition.workspace_id == workspace_id, AgentDefinition.agent_key == agent_key)
    )
    if definition is not None:
        return definition.enabled
    return True


def disabled_agent_keys(db: Session, workspace_id: uuid.UUID) -> set[str]:
    from app.domains.ai_runtime.models import AgentDefinition

    return set(
        db.scalars(
            select(AgentDefinition.agent_key).where(
                AgentDefinition.workspace_id == workspace_id, AgentDefinition.enabled.is_(False)
            )
        )
    )


def db_agent_keys(db: Session, workspace_id: uuid.UUID) -> set[str]:
    """Enabled Agents for compatibility with callers that only need the enabled set."""
    disabled = disabled_agent_keys(db, workspace_id)
    return {key for key in AGENTS if key not in disabled}


def set_agent_enabled(
    db: Session, *, workspace_id: uuid.UUID, agent_key: str, user_id: uuid.UUID, enabled: bool
) -> bool:
    from app.domains import audit
    from app.domains.ai_runtime.models import AgentDefinition

    spec = AGENTS.get(agent_key)
    if spec is None:
        raise NotFound(f"未知 Agent：{agent_key}")
    if spec.category == "system" and not enabled:
        raise ValidationFailed("系统自检 Agent 不能停用")
    definition = db.scalar(
        select(AgentDefinition).where(AgentDefinition.workspace_id == workspace_id, AgentDefinition.agent_key == agent_key)
    )
    if definition is None:
        definition = AgentDefinition(
            workspace_id=workspace_id,
            agent_key=spec.key,
            name=spec.name,
            description=spec.description,
            category=spec.category,
            version=spec.version,
            enabled=enabled,
            task_types=list(spec.task_types),
            output_schema_name=spec.output_schema.__name__,
            artifact_type=spec.artifact_type,
            allowed_tools=list(spec.allowed_tools),
            context_profile=spec.context_profile,
        )
        db.add(definition)
    else:
        definition.enabled = enabled
    audit.record(
        db,
        workspace_id=workspace_id,
        action="agent.enabled_changed",
        entity_type="agent_definition",
        entity_id=definition.id,
        actor_user_id=user_id,
        metadata={"agent_key": agent_key, "enabled": enabled},
    )
    db.commit()
    return enabled


def get_task(db: Session, workspace_id: uuid.UUID, task_id: uuid.UUID) -> AgentTask:
    task = db.scalar(select(AgentTask).where(AgentTask.id == task_id, AgentTask.workspace_id == workspace_id))
    if task is None:
        raise NotFound("任务不存在")
    return task


def list_tasks(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    status: str | None = None,
    agent_key: str | None = None,
    task_type: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[AgentTask], int]:
    stmt: Select = select(AgentTask).where(AgentTask.workspace_id == workspace_id)
    count_stmt = select(func.count()).select_from(AgentTask).where(AgentTask.workspace_id == workspace_id)
    if status:
        stmt = stmt.where(AgentTask.status == status)
        count_stmt = count_stmt.where(AgentTask.status == status)
    if agent_key:
        stmt = stmt.where(AgentTask.agent_key == agent_key)
        count_stmt = count_stmt.where(AgentTask.agent_key == agent_key)
    if task_type:
        stmt = stmt.where(AgentTask.task_type == task_type)
        count_stmt = count_stmt.where(AgentTask.task_type == task_type)
    total = db.scalar(count_stmt) or 0
    items = list(db.scalars(stmt.order_by(AgentTask.created_at.desc()).limit(limit).offset(offset)))
    return items, int(total)


def get_runs(db: Session, workspace_id: uuid.UUID, task_id: uuid.UUID) -> list[AgentTaskRun]:
    get_task(db, workspace_id, task_id)
    return list(db.scalars(select(AgentTaskRun).where(AgentTaskRun.task_id == task_id).order_by(AgentTaskRun.attempt)))


def get_events(db: Session, workspace_id: uuid.UUID, task_id: uuid.UUID) -> list[AgentEvent]:
    get_task(db, workspace_id, task_id)
    return list(db.scalars(select(AgentEvent).where(AgentEvent.task_id == task_id).order_by(AgentEvent.created_at)))


def get_tool_runs(db: Session, workspace_id: uuid.UUID, task_id: uuid.UUID) -> list[AgentToolRun]:
    get_task(db, workspace_id, task_id)
    return list(db.scalars(select(AgentToolRun).where(AgentToolRun.task_id == task_id)))


def get_usage(db: Session, workspace_id: uuid.UUID, task_id: uuid.UUID) -> list[AgentUsageRecord]:
    get_task(db, workspace_id, task_id)
    return list(db.scalars(select(AgentUsageRecord).where(AgentUsageRecord.task_id == task_id)))


def retry(db: Session, *, workspace_id: uuid.UUID, task_id: uuid.UUID, user_id: uuid.UUID) -> AgentTask:
    task = get_task(db, workspace_id, task_id)
    if task.status != TASK_FAILED:
        raise Conflict("只有失败的任务可以重试", details={"status": task.status})
    if task.attempts >= task.max_attempts:
        raise Conflict(
            f"已达最大尝试次数（{task.max_attempts}）",
            details={"attempts": task.attempts, "max_attempts": task.max_attempts},
        )
    transition(
        db,
        entity="task",
        current_state=task.status,
        target_state=TASK_QUEUED,
        workspace_id=workspace_id,
        entity_id=task.id,
        actor_user_id=user_id,
        metadata={"attempts": task.attempts},
    )
    task.status = TASK_QUEUED
    task.error_code = None
    task.error_message = None
    task.started_at = None
    task.finished_at = None
    db.add(
        AgentEvent(
            workspace_id=workspace_id,
            task_id=task.id,
            event_type="task.retry_requested",
            payload={"attempts": task.attempts},
        )
    )
    db.commit()
    return task


def request_cancel(db: Session, *, workspace_id: uuid.UUID, task_id: uuid.UUID, user_id: uuid.UUID) -> AgentTask:
    task = get_task(db, workspace_id, task_id)
    if task.status in TASK_TERMINAL:
        raise Conflict("任务已结束，无法取消", details={"status": task.status})
    if task.status == "queued":
        transition(
            db,
            entity="task",
            current_state=task.status,
            target_state="cancelled",
            workspace_id=workspace_id,
            entity_id=task.id,
            actor_user_id=user_id,
        )
        task.status = "cancelled"
        task.finished_at = datetime.now(UTC)
    else:
        task.cancel_requested = True
    db.add(
        AgentEvent(
            workspace_id=workspace_id,
            task_id=task.id,
            event_type="task.cancel_requested",
            payload={"by": str(user_id)},
        )
    )
    db.commit()
    return task


def task_stats(db: Session, workspace_id: uuid.UUID) -> dict[str, Any]:
    rows = db.execute(
        select(AgentTask.status, func.count()).where(AgentTask.workspace_id == workspace_id).group_by(AgentTask.status)
    ).all()
    return {status: int(count) for status, count in rows}


