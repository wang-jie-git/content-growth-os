"""Knowledge service: scope inheritance, approval gate, context retrieval."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.domains import audit
from app.domains.knowledge import semantic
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
    query: str | None = None,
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
    # Each token is a separate AND clause; OR is only between title and body.
    for pattern in knowledge_query_tokens(query):
        clauses.append(_token_matches(pattern))
    return clauses


def _token_matches(pattern: str) -> Any:
    return or_(
        KnowledgeItem.title.ilike(pattern, escape="\\"),
        KnowledgeItem.body.ilike(pattern, escape="\\"),
    )


def _title_hit_count(tokens: list[str]) -> Any:
    return sum(
        (case((KnowledgeItem.title.ilike(pattern, escape="\\"), 1), else_=0) for pattern in tokens),
        0,
    )


def knowledge_query_tokens(query: str | None) -> list[str]:
    """Closed lexical query: literal tokens joined by AND, never SQL wildcards.

    Empty, over-8-token, over-80-char-token and over-200-char queries return no
    tokens. Callers that require a search should treat that as no matches, not as
    a request for every item; listing endpoints retain their existing all-items path.
    """
    normalized = str(query or "").strip().lower()
    if not normalized:
        return []
    words = normalized.split()
    if len(words) > 8 or any(len(word) > 80 for word in words) or len(normalized) > 200:
        return []
    tokens: list[str] = []
    for word in words:
        escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        token = f"%{escaped}%"
        if token not in tokens:
            tokens.append(token)
    return tokens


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
    query: str | None = None,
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
        query=query,
    )
    if active_only:
        filters.extend(_active_filters())
    tokens = knowledge_query_tokens(query)
    ordering: list[Any] = [KnowledgeItem.created_at.desc()]
    if tokens:
        ordering = [_title_hit_count(tokens).desc(), KnowledgeItem.created_at.desc()]
    stmt = (
        select(KnowledgeItem)
        .where(*filters)
        .order_by(*ordering)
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
    query: str | None = None,
) -> int:
    filters = _item_filters(
        db,
        workspace_id,
        brand_id=brand_id,
        project_id=project_id,
        status=status,
        category=category,
        include_children=include_children,
        query=query,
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
    semantic.invalidate(item)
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
    semantic.invalidate(item)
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
    db: Session,
    workspace_id: uuid.UUID,
    *,
    brand_id: uuid.UUID | None,
    project_id: uuid.UUID | None,
    query: str | None = None,
    ranking_query: str | None = None,
    limit: int = 40,
) -> list[dict[str, Any]]:
    """Approved, unexpired, in-scope knowledge for an agent prompt.

    ``query`` is a deliberate search: every token must match title/body, otherwise no
    knowledge is injected. ``ranking_query`` only orders the normal approved set by title
    hit count; it never turns a plan description into a hard filter. This is deterministic
    lexical ranking, not semantic retrieval.
    """
    brand_id = brand_id or resolve_brand(db, project_id)
    filters = [scope_filter(workspace_id, brand_id=brand_id, project_id=project_id), *_active_filters()]
    requested_search = bool(str(query or "").strip())
    tokens = knowledge_query_tokens(query if requested_search else ranking_query)
    if requested_search and not tokens:
        return []
    for pattern in tokens:
        if requested_search:
            filters.append(_token_matches(pattern))
    ordering: list[Any] = [KnowledgeItem.created_at.desc()]
    if tokens:
        ordering = [_title_hit_count(tokens).desc(), KnowledgeItem.created_at.desc()]
    rows = list(
        db.scalars(
            select(KnowledgeItem)
            .where(*filters)
            .order_by(*ordering)
            .limit(max(1, min(int(limit), 100)))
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
            # Read-only retrieval: vectors must come from an explicit backfill/log ingestion.
            "embedding": retrieval_vector(r),
        }
        for r in rows
    ]


def retrieval_vector(row: Any) -> list[float] | None:
    """Internal-only vector read; callers must strip it before prompt/citation output."""
    return semantic.validate_embedding_json(getattr(row, "embedding", None))


def rank_hybrid(
    items: list[dict[str, Any]],
    *,
    query: str | None,
    ranking_query: str | None,
    embedder: semantic.Embedder | None = None,
) -> list[dict[str, Any]]:
    """Order the bounded, already authorized candidate set (ADR-0032).

    Lexical rows are always retained. When an embedder is configured, similarity is
    only a tie-break within equal keyword rank; an outage falls back to lexical order.
    """
    return semantic.rank(items, query or "", ranking_query, embedder=embedder)
