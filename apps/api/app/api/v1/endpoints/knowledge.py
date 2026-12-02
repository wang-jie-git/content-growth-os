"""Knowledge endpoints (ADR-0005)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, status

from app.api.envelopes import Page
from app.api.pagination import Pagination, pagination
from app.core.dependencies import DbSession, WsCtx
from app.core.errors import Conflict
from app.domains.knowledge import inspection, service
from app.domains.knowledge.schemas import KnowledgeCreateIn, KnowledgeOut, KnowledgeStatusIn, KnowledgeUpdateIn

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["knowledge"])


@router.get("/knowledge", response_model=Page[KnowledgeOut])
def list_knowledge(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    brand_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    category: str | None = None,
    active_only: bool = False,
    query: str | None = None,
) -> Page[KnowledgeOut]:
    """Lexical title/body search; ``active_only`` also means approved and unexpired.

    Multiple words are joined with AND. ``%``, ``_`` and ``\\`` are literals, and an
    over-limit query returns no matches rather than silently listing every item.
    """
    query = query.strip() if query is not None else None
    items = service.list_items(
        db,
        ctx.workspace.id,
        brand_id=brand_id,
        project_id=project_id,
        status=status_filter,
        category=category,
        active_only=active_only,
        query=query or None,
        limit=page.limit,
        offset=page.offset,
    )
    total = service.count_items(
        db,
        ctx.workspace.id,
        brand_id=brand_id,
        project_id=project_id,
        status=status_filter,
        category=category,
        active_only=active_only,
        query=query or None,
    )
    if query and not service.knowledge_query_tokens(query):
        items, total = [], 0
    return Page(items=[KnowledgeOut.model_validate(i) for i in items], total=total, next_cursor=page.next_cursor(total))


@router.get("/knowledge/{item_id}", response_model=KnowledgeOut)
def get_knowledge(item_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> KnowledgeOut:
    return KnowledgeOut.model_validate(service.get_item(db, ctx.workspace.id, item_id))


@router.get("/knowledge/{item_id}/inspection")
def inspect_knowledge(item_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Any:
    """Read-only provenance and conflict evidence (ADR-0017); never changes the item."""
    return inspection.to_dict(inspection.inspect_item(db, ctx.workspace.id, item_id))


@router.post("/knowledge", response_model=KnowledgeOut, status_code=status.HTTP_201_CREATED)
def create_knowledge(payload: KnowledgeCreateIn, db: DbSession, ctx: WsCtx) -> KnowledgeOut:
    ctx.require("editor")
    item = service.create_item(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        scope_type=payload.scope_type,
        scope_id=payload.scope_id,
        category=payload.category,
        title=payload.title,
        body=payload.body,
        source_type="manual",
        source_ids=[],
        confidence=payload.confidence,
        expires_at=payload.expires_at,
    )
    return KnowledgeOut.model_validate(item)


@router.patch("/knowledge/{item_id}", response_model=KnowledgeOut)
def update_knowledge(
    item_id: uuid.UUID, payload: KnowledgeUpdateIn, db: DbSession, ctx: WsCtx
) -> KnowledgeOut:
    """Editing approved knowledge reopens it for human approval (ADR-0016)."""
    ctx.require("editor")
    item = service.update_item(
        db,
        workspace_id=ctx.workspace.id,
        item_id=item_id,
        user_id=ctx.user.id,
        changes=payload.model_dump(exclude_unset=True),
    )
    return KnowledgeOut.model_validate(item)


@router.post("/knowledge/{item_id}/archive", response_model=KnowledgeOut)
def archive_knowledge(item_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> KnowledgeOut:
    """Soft archive: keeps record and provenance; never physically deletes."""
    ctx.require("editor")
    item = service.archive_item(db, workspace_id=ctx.workspace.id, item_id=item_id, user_id=ctx.user.id)
    return KnowledgeOut.model_validate(item)


@router.post("/knowledge/{item_id}/status", response_model=KnowledgeOut)
def change_status(item_id: uuid.UUID, payload: KnowledgeStatusIn, db: DbSession, ctx: WsCtx) -> KnowledgeOut:
    """Approving knowledge is a human decision; AI-proposed items need this to be usable."""
    ctx.require("editor")
    item = service.change_status(db, workspace_id=ctx.workspace.id, item_id=item_id, user_id=ctx.user.id, status=payload.status)
    return KnowledgeOut.model_validate(item)


@router.post("/projects/{project_id}/diagnose", status_code=status.HTTP_201_CREATED)
def diagnose(project_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Any:
    ctx.require("editor")
    from app.domains.insights import service as insights_service

    data = insights_service.analytics(db, ctx.workspace.id, project_id=project_id)
    if not data["metric_ids"]:
        raise Conflict("还没有指标数据：先导入平台导出，再做诊断")
    from app.domains.orchestration import engine

    plan = engine.create_plan(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        workflow_key="diagnose",
        objective=f"基于 {len(data['metric_ids'])} 条真实指标做一次内容诊断。",
        project_id=project_id,
        title="内容诊断",
    )
    from app.api.v1.endpoints.projects import _plan_detail

    return _plan_detail(db, ctx.workspace.id, plan.id)


@router.post("/projects/{project_id}/extract-knowledge", status_code=status.HTTP_201_CREATED)
def extract_knowledge(project_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Any:
    ctx.require("editor")
    from app.domains.insights import service as insights_service

    rows = insights_service.list_insights(db, ctx.workspace.id, project_id=project_id, limit=100)
    reviewable = [r for r in rows if r.status in ("accepted", "applied")]
    if not reviewable:
        raise Conflict("还没有被采纳的洞察：经验需要建立在已验证的结论上")
    from app.domains.orchestration import engine

    plan = engine.create_plan(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        workflow_key="extract_knowledge",
        objective=f"从 {len(reviewable)} 条已采纳洞察里提炼可复用经验。",
        project_id=project_id,
        title="沉淀经验",
    )
    from app.api.v1.endpoints.projects import _plan_detail

    return _plan_detail(db, ctx.workspace.id, plan.id)


@router.get("/knowledge-embeddings/status")
def embedding_status(db: DbSession, ctx: WsCtx) -> Any:
    """Auditable vector coverage; never triggers a provider call or returns a vector."""
    from app.domains.knowledge import semantic

    return semantic.summary(db, ctx.workspace.id)


@router.post("/knowledge-embeddings/backfill")
def backfill_embeddings(db: DbSession, ctx: WsCtx) -> Any:
    """Explicit, bounded refresh after approval/edit; owner/admin only (ADR-0032)."""
    from app.domains.knowledge import semantic

    ctx.require("admin")
    return semantic.backfill(db, ctx.workspace.id, user_id=ctx.user.id)
