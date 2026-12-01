"""Knowledge service: scope inheritance, approval gate, context retrieval."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.domains import audit
from app.domains.knowledge.models import (
    KNOWLEDGE_CATEGORIES,
    KNOWLEDGE_STATUSES,
    SCOPE_TYPES,
    KnowledgeItem,
)

# Fields whose change invalidates a prior human approval (ADR-0016).
APPROVAL_BEARING_FIELDS = ("title", "body", "category", "confidence", "scope_type", "scope_id", "expires_at")
# Audit rows keep full old/new values for metadata, but not whole long-form bodies.
_AUDIT_TEXT_LIMIT = 200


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
    active_only: bool = False,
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
    if active_only:
        filters.extend(_active_filters())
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
    active_only: bool = False,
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
    if active_only:
        filters.extend(_active_filters())
    return int(db.scalar(select(func.count()).select_from(KnowledgeItem).where(*filters)) or 0)


def _active_filters() -> list[Any]:
    now = datetime.now(UTC)
    return [
        KnowledgeItem.status == "approved",
        or_(KnowledgeItem.expires_at.is_(None), KnowledgeItem.expires_at > now),
    ]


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


def _validate_scope(scope_type: str, scope_id: uuid.UUID | None) -> None:
    if scope_type not in SCOPE_TYPES:
        raise Conflict(f"未知的作用域：{scope_type}")
    if scope_type == "workspace" and scope_id is not None:
        raise Conflict("workspace 级知识不应带 scope_id")
    if scope_type != "workspace" and scope_id is None:
        raise Conflict(f"{scope_type} 级知识必须指明 scope_id")


def _audit_value(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str) and len(value) > _AUDIT_TEXT_LIMIT:
        return {
            "sha256": hashlib.sha256(value.encode("utf-8")).hexdigest(),
            "length": len(value),
        }
    return value


def update_item(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    item_id: uuid.UUID,
    user_id: uuid.UUID,
    changes: dict[str, Any],
) -> KnowledgeItem:
    """Apply a partial edit and reopen approval when approved text changes (ADR-0016).

    ``changes`` only contains fields explicitly sent by the client. Status and
    provenance are not editable through this path.
    """
    illegal = set(changes) - set(APPROVAL_BEARING_FIELDS)
    if illegal:
        raise Conflict(f"不可编辑的字段：{', '.join(sorted(illegal))}")
    if "category" in changes and changes["category"] not in KNOWLEDGE_CATEGORIES:
        raise Conflict(f"未知的知识分类：{changes['category']}")
    item = get_item(db, workspace_id, item_id)

    if "scope_type" in changes:
        target_scope_id = changes.get("scope_id", item.scope_id)
        _validate_scope(changes["scope_type"], target_scope_id)
    if "scope_id" in changes:
        target_scope_type = changes.get("scope_type", item.scope_type)
        _validate_scope(target_scope_type, changes["scope_id"])

    before = {field: getattr(item, field) for field in changes}
    changed = {field: value for field, value in changes.items() if getattr(item, field) != value}
    if not changed:
        return item

    for field, value in changed.items():
        setattr(item, field, value)
    reopened = item.status == "approved"
    if reopened:
        item.status = "proposed"
        item.approved_at = None
        item.approved_by = None

    audit.record(
        db,
        workspace_id=workspace_id,
        action="knowledge.updated",
        entity_type="knowledge_item",
        entity_id=item.id,
        actor_user_id=user_id,
        metadata={
            "fields": sorted(changed),
            "before": {field: _audit_value(before[field]) for field in changed},
            "after": {field: _audit_value(changed[field]) for field in changed},
            "reopened": reopened,
        },
    )
    db.commit()
    return item


def archive_item(db: Session, *, workspace_id: uuid.UUID, item_id: uuid.UUID, user_id: uuid.UUID) -> KnowledgeItem:
    """Soft-retire an item. Records and provenance are kept for traceability."""
    item = get_item(db, workspace_id, item_id)
    already_archived = item.status == "archived"
    item.status = "archived"
    item.approved_at = None
    item.approved_by = None
    audit.record(
        db,
        workspace_id=workspace_id,
        action="knowledge.archived",
        entity_type="knowledge_item",
        entity_id=item.id,
        actor_user_id=user_id,
        metadata={"already_archived": already_archived},
    )
    db.commit()
    return item


def active_knowledge(
    db: Session, workspace_id: uuid.UUID, *, brand_id: uuid.UUID | None, project_id: uuid.UUID | None
) -> list[dict[str, Any]]:
    """What the Context Builder may inject: approved, unexpired, in scope."""
    brand_id = brand_id or resolve_brand(db, project_id)
    rows = list(
        db.scalars(
            select(KnowledgeItem).where(
                scope_filter(workspace_id, brand_id=brand_id, project_id=project_id),
                *_active_filters(),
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
            # Let the prompt tell an old-but-valid rule from a current one (ADR-0017).
            "approved_at": r.approved_at.isoformat() if r.approved_at else None,
            "expires_at": r.expires_at.isoformat() if r.expires_at else None,
        }
        for r in rows
    ]
