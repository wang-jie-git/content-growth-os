"""Five blueprint §27.10 memory types over the existing ``agent_memories`` table.

``working`` is ephemeral working context (default 24h, no approval gate). The other
four types are durable and require explicit human approval before an Agent may use
them. This module is the only read/write path for that previously dormant table;
its lifecycle fields intentionally reuse the table created in Phase 1 (ADR-0007).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.domains import audit
from app.domains.ai_runtime.models import AgentMemory
from app.domains.knowledge import semantic
from app.domains.knowledge.service import resolve_brand

MEMORY_TYPES = ("working", "project", "brand", "production", "growth")
DURABLE_MEMORY_TYPES = ("project", "brand", "production", "growth")
APPROVAL_STATUSES = ("proposed", "approved", "rejected", "expired")
SCOPE_TYPES = ("workspace", "brand", "project")
WORKING_DEFAULT_TTL = timedelta(hours=24)
# approved/source timestamps are lifecycle facts, not editable free text.
_IMMUTABLE_FIELDS = {"approval_status", "provenance", "source_task_id", "workspace_id"}
_EDITABLE_FIELDS = {"title", "content", "confidence", "scope_type", "scope_id", "expires_at", "provenance"}


def _validate_scope(scope_type: str, scope_id: uuid.UUID | None) -> None:
    if scope_type not in SCOPE_TYPES:
        raise Conflict(f"未知的作用域：{scope_type}")
    if scope_type == "workspace" and scope_id is not None:
        raise Conflict("workspace 级记忆不应带 scope_id")
    if scope_type != "workspace" and scope_id is None:
        raise Conflict(f"{scope_type} 级记忆必须指明 scope_id")


def _validate_scope_owner(db: Session, workspace_id: uuid.UUID, scope_type: str, scope_id: uuid.UUID | None) -> None:
    """A scope id from another workspace must never be accepted or echoed."""
    if scope_id is None:
        return
    from app.domains.brands.models import Brand
    from app.domains.projects.models import ContentProject

    model = Brand if scope_type == "brand" else ContentProject
    row = db.scalar(select(model).where(model.id == scope_id, model.workspace_id == workspace_id))
    if row is None:
        raise NotFound(f"{scope_type} 作用域不存在")


def _memory_scope_filter(workspace_id: uuid.UUID, *, brand_id: uuid.UUID | None, project_id: uuid.UUID | None) -> Any:
    clauses = [(AgentMemory.scope_type == "workspace") & (AgentMemory.scope_id.is_(None))]
    if brand_id:
        clauses.append((AgentMemory.scope_type == "brand") & (AgentMemory.scope_id == brand_id))
    if project_id:
        clauses.append((AgentMemory.scope_type == "project") & (AgentMemory.scope_id == project_id))
    return (AgentMemory.workspace_id == workspace_id) & or_(*clauses)


def _now() -> datetime:
    return datetime.now(UTC)


def _is_expired(row: AgentMemory, now: datetime | None = None) -> bool:
    return bool(row.expires_at and row.expires_at <= (now or _now()))


def _active_filter(now: datetime) -> Any:
    return or_(AgentMemory.expires_at.is_(None), AgentMemory.expires_at > now)


def expire_due(db: Session, workspace_id: uuid.UUID) -> int:
    """Persist the approved→expired transition when a durable memory's deadline passes.

    An expired memory was already human-approved; we record the lifecycle change so
    the console does not show stale approval. Items with a future/absent deadline are untouched.
    """
    now = _now()
    rows = list(
        db.scalars(
            select(AgentMemory).where(
                AgentMemory.workspace_id == workspace_id,
                AgentMemory.approval_status == "approved",
                AgentMemory.expires_at.is_not(None),
                AgentMemory.expires_at <= now,
            )
        )
    )
    for row in rows:
        row.approval_status = "expired"
        audit.record(
            db,
            workspace_id=workspace_id,
            action="memory.expired",
            entity_type="agent_memory",
            entity_id=row.id,
            actor_kind="system",
            metadata={"memory_type": row.memory_type, "expires_at": row.expires_at.isoformat() if row.expires_at else None},
        )
    return len(rows)


def _search_clause(query: str) -> Any:
    normalized = str(query).strip()[:100]
    escaped = normalized.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = "%" + escaped + "%"
    return or_(AgentMemory.title.ilike(pattern, escape="\\"), AgentMemory.content.ilike(pattern, escape="\\"))


def _get_row(db: Session, workspace_id: uuid.UUID, memory_id: uuid.UUID) -> AgentMemory:
    row = db.scalar(select(AgentMemory).where(AgentMemory.id == memory_id, AgentMemory.workspace_id == workspace_id))
    if row is None:
        raise NotFound("记忆不存在")
    return row


def create(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID | None,
    memory_type: str,
    scope_type: str,
    scope_id: uuid.UUID | None,
    title: str,
    content: str,
    confidence: str = "medium",
    expires_at: datetime | None = None,
    provenance: dict[str, Any] | None = None,
    source_task_id: uuid.UUID | None = None,
    approved: bool = False,
) -> AgentMemory:
    if memory_type not in MEMORY_TYPES:
        raise Conflict(f"未知的记忆类型：{memory_type}")
    if memory_type == "working":
        if approved:
            raise Conflict("working 记忆是临时上下文，不适用人工批准")
        expires_at = expires_at or (_now() + WORKING_DEFAULT_TTL)
        approval_status = "approved"
    else:
        approval_status = "approved" if approved else "proposed"
        if approved and expires_at is None:
            raise Conflict("持久记忆批准时必须设置过期/复评日期")
    _validate_scope(scope_type, scope_id)
    _validate_scope_owner(db, workspace_id, scope_type, scope_id)
    if expires_at is not None and expires_at <= _now():
        raise Conflict("记忆的过期/复评日期必须晚于当前时间")
    if source_task_id is not None:
        from app.domains.ai_runtime.models import AgentTask

        task = db.scalar(select(AgentTask).where(AgentTask.id == source_task_id, AgentTask.workspace_id == workspace_id))
        if task is None:
            raise NotFound("来源任务不存在")
    row = AgentMemory(
        workspace_id=workspace_id,
        memory_type=memory_type,
        scope_type=scope_type,
        scope_id=scope_id,
        title=title[:240],
        content=content,
        provenance=provenance or {},
        confidence=confidence[:16],
        approval_status=approval_status,
        reviewed_at=_now() if approved or memory_type == "working" else None,
        expires_at=expires_at,
        source_task_id=source_task_id,
    )
    db.add(row)
    db.flush()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="memory.created",
        entity_type="agent_memory",
        entity_id=row.id,
        actor_user_id=user_id,
        metadata={"memory_type": memory_type, "scope": scope_type, "approval_status": approval_status},
    )
    db.commit()
    return row


def list_rows(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    memory_type: str | None = None,
    approval_status: str | None = None,
    brand_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    query: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[AgentMemory]:
    expire_due(db, workspace_id)
    filters = [AgentMemory.workspace_id == workspace_id]
    if memory_type:
        if memory_type not in MEMORY_TYPES:
            raise Conflict(f"未知的记忆类型：{memory_type}")
        filters.append(AgentMemory.memory_type == memory_type)
    if approval_status:
        if approval_status not in APPROVAL_STATUSES:
            raise Conflict(f"未知的批准状态：{approval_status}")
        filters.append(AgentMemory.approval_status == approval_status)
    if brand_id or project_id:
        filters.append(
            _memory_scope_filter(workspace_id, brand_id=brand_id or resolve_brand(db, project_id), project_id=project_id)
        )
    if query and str(query).strip():
        filters.append(_search_clause(query))
    db.commit()
    stmt = (
        select(AgentMemory)
        .where(*filters)
        .order_by(AgentMemory.memory_type, AgentMemory.created_at.desc())
        .limit(max(1, min(int(limit), 100)))
        .offset(max(0, int(offset)))
    )
    return list(db.scalars(stmt))


def count_rows(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    memory_type: str | None = None,
    approval_status: str | None = None,
    brand_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    query: str | None = None,
) -> int:
    filters = [AgentMemory.workspace_id == workspace_id]
    if memory_type:
        filters.append(AgentMemory.memory_type == memory_type)
    if approval_status:
        filters.append(AgentMemory.approval_status == approval_status)
    if brand_id or project_id:
        filters.append(
            _memory_scope_filter(workspace_id, brand_id=brand_id or resolve_brand(db, project_id), project_id=project_id)
        )
    if query and str(query).strip():
        filters.append(_search_clause(query))
    return int(db.scalar(select(func.count()).select_from(AgentMemory).where(*filters)) or 0)


def update(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    memory_id: uuid.UUID,
    user_id: uuid.UUID,
    changes: dict[str, Any],
) -> AgentMemory:
    row = _get_row(db, workspace_id, memory_id)
    if row.approval_status in ("rejected", "expired"):
        raise Conflict("已拒绝或已过期/归档的记忆不能直接编辑；请新建一条记忆重新审批")
    unknown = set(changes) - _EDITABLE_FIELDS
    if unknown:
        raise Conflict(f"不支持修改字段：{', '.join(sorted(unknown))}")
    if "scope_type" in changes or "scope_id" in changes:
        scope_type = changes.get("scope_type", row.scope_type)
        scope_id = changes.get("scope_id", row.scope_id)
        _validate_scope(scope_type, scope_id)
        _validate_scope_owner(db, workspace_id, scope_type, scope_id)
    if "expires_at" in changes and changes["expires_at"] is not None and changes["expires_at"] <= _now():
        raise Conflict("记忆的过期/复评日期必须晚于当前时间")
    if row.memory_type in DURABLE_MEMORY_TYPES and row.approval_status == "approved":
        # Editing approved durable memory reopens it for review.
        row.approval_status = "proposed"
        row.reviewed_at = None
    for key, value in changes.items():
        if key == "provenance":
            row.provenance = value or {}
        else:
            setattr(row, key, value[:240] if key == "title" else value)
    semantic.invalidate(row)
    audit.record(
        db,
        workspace_id=workspace_id,
        action="memory.updated",
        entity_type="agent_memory",
        entity_id=row.id,
        actor_user_id=user_id,
        metadata={"fields": sorted(changes), "approval_status": row.approval_status},
    )
    db.commit()
    return row


def change_status(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    memory_id: uuid.UUID,
    user_id: uuid.UUID,
    approval_status: str,
    expires_at: datetime | None = None,
) -> AgentMemory:
    row = _get_row(db, workspace_id, memory_id)
    if row.memory_type == "working":
        raise Conflict("working 记忆是临时上下文，不适用人工批准")
    if approval_status not in APPROVAL_STATUSES or approval_status in ("expired", "proposed"):
        raise Conflict("人工只能批准或拒绝持久记忆；expired 由过期时间自动触发")
    if approval_status == "approved":
        deadline = expires_at or row.expires_at
        if deadline is None or deadline <= _now():
            raise Conflict("批准持久记忆必须设置未来的过期/复评日期")
        row.expires_at = deadline
        row.reviewed_at = _now()
    row.approval_status = approval_status
    audit.record(
        db,
        workspace_id=workspace_id,
        action=f"memory.{approval_status}",
        entity_type="agent_memory",
        entity_id=row.id,
        actor_user_id=user_id,
        metadata={"memory_type": row.memory_type},
    )
    db.commit()
    return row


def archive(db: Session, *, workspace_id: uuid.UUID, memory_id: uuid.UUID, user_id: uuid.UUID) -> AgentMemory:
    """No physical delete: archive makes memory unusable but preserves its lifecycle history."""
    row = _get_row(db, workspace_id, memory_id)
    if row.approval_status == "expired" and row.memory_type == "working":
        raise Conflict("working 临时记忆已结束，无需归档")
    row.approval_status = "expired"
    semantic.invalidate(row)
    if row.memory_type == "working":
        row.expires_at = _now()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="memory.archived",
        entity_type="agent_memory",
        entity_id=row.id,
        actor_user_id=user_id,
        metadata={"memory_type": row.memory_type},
    )
    db.commit()
    return row


def retrieval_rows(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    brand_id: uuid.UUID | None,
    project_id: uuid.UUID | None,
    limit: int = 40,
) -> list[dict[str, Any]]:
    """Only approved, unexpired, in-scope durable memories may reach an Agent."""
    brand_id = brand_id or resolve_brand(db, project_id)
    rows = list(
        db.scalars(
            select(AgentMemory)
            .where(
                AgentMemory.workspace_id == workspace_id,
                AgentMemory.memory_type.in_(DURABLE_MEMORY_TYPES),
                AgentMemory.approval_status == "approved",
                _active_filter(_now()),
                _memory_scope_filter(workspace_id, brand_id=brand_id, project_id=project_id),
            )
            .order_by(AgentMemory.reviewed_at.desc().nullslast(), AgentMemory.created_at.desc())
            .limit(max(1, min(int(limit), 100)))
        )
    )
    return [
        {
            "id": str(r.id),
            "memory_type": r.memory_type,
            "scope_type": r.scope_type,
            "category": r.memory_type,
            "title": r.title,
            "body": r.content,
            "confidence": r.confidence,
            "source_type": "memory",
            "approved_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
            "expires_at": r.expires_at.isoformat() if r.expires_at else None,
            "embedding": semantic.validate_embedding_json(r.embedding),
        }
        for r in rows
    ]
