"""Knowledge service: scope inheritance, approval gate, context retrieval."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.domains import audit
from app.domains.knowledge.models import (
    KNOWLEDGE_STATUSES,
    SCOPE_TYPES,
    KnowledgeItem,
)


def resolve_brand(db: Session, project_id: uuid.UUID | None) -> uuid.UUID | None:
    """A project query must also see its own brand's items; derive the brand from the project."""
    if project_id is None:
        return None
    from app.domains.projects.models import ContentProject

    project = db.get(ContentProject, project_id)
    return project.brand_id if project else None


def scope_filter(workspace_id: uuid.UUID, *, brand_id: uuid.UUID | None, project_id: uuid.UUID | None) -> Any:
    """project ∪ its brand ∪ workspace — never a sibling brand (ADR-0005)."""
    clauses = [(KnowledgeItem.scope_type == "workspace") & (KnowledgeItem.scope_id.is_(None))]
    if brand_id:
        clauses.append((KnowledgeItem.scope_type == "brand") & (KnowledgeItem.scope_id == brand_id))
    if project_id:
        clauses.append((KnowledgeItem.scope_type == "project") & (KnowledgeItem.scope_id == project_id))
    return (KnowledgeItem.workspace_id == workspace_id) & or_(*clauses)


def _item_filters(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    brand_id: uuid.UUID | None,
    project_id: uuid.UUID | None,
    status: str | None,
    category: str | None,
    include_children: bool,
) -> list[Any]:
    if include_children and (brand_id or project_id):
        brand_id = brand_id or resolve_brand(db, project_id)
        clauses: list[Any] = [scope_filter(workspace_id, brand_id=brand_id, project_id=project_id)]
    else:
        clauses = [KnowledgeItem.workspace_id == workspace_id]
        if brand_id:
            clauses.append((KnowledgeItem.scope_type == "brand") & (KnowledgeItem.scope_id == brand_id))
        elif project_id:
            clauses.append((KnowledgeItem.scope_type == "project") & (KnowledgeItem.scope_id == project_id))
    if status:
        clauses.append(KnowledgeItem.status == status)
    if category:
        clauses.append(KnowledgeItem.category == category)
    return clauses


def list_items(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    brand_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    status: str | None = None,
    category: str | None = None,
    include_children: bool = True,
    limit: int = 20,
    offset: int = 0,
) -> list[KnowledgeItem]:
    filters = _item_filters(
        db,
        workspace_id,
        brand_id=brand_id,
        project_id=project_id,
        status=status,
        category=category,
        include_children=include_children,
    )
    stmt = (
        select(KnowledgeItem)
        .where(*filters)
        .order_by(KnowledgeItem.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def count_items(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    brand_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    status: str | None = None,
    category: str | None = None,
    include_children: bool = True,
) -> int:
    filters = _item_filters(
        db,
        workspace_id,
        brand_id=brand_id,
        project_id=project_id,
        status=status,
        category=category,
        include_children=include_children,
    )
    return int(db.scalar(select(func.count()).select_from(KnowledgeItem).where(*filters)) or 0)


def get_item(db: Session, workspace_id: uuid.UUID, item_id: uuid.UUID) -> KnowledgeItem:
    item = db.scalar(select(KnowledgeItem).where(KnowledgeItem.id == item_id, KnowledgeItem.workspace_id == workspace_id))
    if item is None:
        raise NotFound("知识条目不存在")
    return item


def create_item(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID | None,
    scope_type: str,
    scope_id: uuid.UUID | None,
    category: str,
    title: str,
    body: str,
    source_type: str,
    source_ids: list[str],
    confidence: str = "low",
    expires_at: datetime | None = None,
    task_id: uuid.UUID | None = None,
    status: str = "proposed",
) -> KnowledgeItem:
    if scope_type not in SCOPE_TYPES:
        raise Conflict(f"未知的作用域：{scope_type}")
    if scope_type == "workspace" and scope_id is not None:
        raise Conflict("workspace 级知识不应带 scope_id")
    if scope_type != "workspace" and scope_id is None:
        raise Conflict(f"{scope_type} 级知识必须指明 scope_id")
    # Provenance is mandatory: a claim with no origin can never be audited.
    if source_type != "manual" and not source_ids:
        raise Conflict("缺少出处：AI 产出的知识必须关联来源（insight / review / content）")

    item = KnowledgeItem(
        workspace_id=workspace_id,
        scope_type=scope_type,
        scope_id=scope_id,
        category=category,
        title=title[:240],
        body=body,
        source_type=source_type,
        source_ids=[str(s) for s in source_ids],
        confidence=confidence[:16],
        status=status,
        owner_user_id=user_id,
        expires_at=expires_at,
        task_id=task_id,
        created_by=user_id,
    )
    db.add(item)
    audit.record(
        db,
        workspace_id=workspace_id,
        action="knowledge.created",
        entity_type="knowledge_item",
        entity_id=item.id,
        actor_user_id=user_id,
        metadata={"scope": scope_type, "category": category},
    )
    db.commit()
    return item


def change_status(db: Session, *, workspace_id: uuid.UUID, item_id: uuid.UUID, user_id: uuid.UUID, status: str) -> KnowledgeItem:
    """Only a human approves knowledge. AI-proposed items start as ``proposed``."""
    if status not in KNOWLEDGE_STATUSES:
        raise Conflict(f"未知状态：{status}")
    item = get_item(db, workspace_id, item_id)
    item.status = status
    if status == "approved":
        item.approved_at = datetime.now(UTC)
        item.approved_by = user_id
    audit.record(
        db,
        workspace_id=workspace_id,
        action=f"knowledge.{status}",
        entity_type="knowledge_item",
        entity_id=item.id,
        actor_user_id=user_id,
        metadata={},
    )
    db.commit()
    return item


def active_knowledge(
    db: Session, workspace_id: uuid.UUID, *, brand_id: uuid.UUID | None, project_id: uuid.UUID | None
) -> list[dict[str, Any]]:
    """What the Context Builder may inject: approved, unexpired, in scope."""
    now = datetime.now(UTC)
    brand_id = brand_id or resolve_brand(db, project_id)
    rows = list(
        db.scalars(
            select(KnowledgeItem).where(
                scope_filter(workspace_id, brand_id=brand_id, project_id=project_id),
                KnowledgeItem.status == "approved",
                or_(KnowledgeItem.expires_at.is_(None), KnowledgeItem.expires_at > now),
            )
        )
    )
    return [
        {
            "id": str(r.id),
            "scope_type": r.scope_type,
            "category": r.category,
            "title": r.title,
            "body": r.body,
            "confidence": r.confidence,
            "source_type": r.source_type,
        }
        for r in rows
    ]
