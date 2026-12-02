"""Memory controls (blueprint §27.10; ADR-0031)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status

from app.api.envelopes import Page
from app.api.pagination import Pagination, pagination
from app.core.dependencies import DbSession, WsCtx
from app.domains.knowledge import memory
from app.domains.knowledge.memory_schemas import MemoryCreateIn, MemoryOut, MemoryStatusIn, MemoryUpdateIn

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["memories"])


@router.get("/memories", response_model=Page[MemoryOut])
def list_memories(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    memory_type: str | None = None,
    approval_status: str | None = None,
    brand_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    query: str | None = None,
) -> Page[MemoryOut]:
    rows = memory.list_rows(
        db,
        ctx.workspace.id,
        memory_type=memory_type,
        approval_status=approval_status,
        brand_id=brand_id,
        project_id=project_id,
        query=query,
        limit=page.limit,
        offset=page.offset,
    )
    total = memory.count_rows(
        db,
        ctx.workspace.id,
        memory_type=memory_type,
        approval_status=approval_status,
        brand_id=brand_id,
        project_id=project_id,
        query=query,
    )
    return Page(items=[MemoryOut.model_validate(r) for r in rows], total=total, next_cursor=page.next_cursor(total))


@router.post("/memories", response_model=MemoryOut, status_code=status.HTTP_201_CREATED)
def create_memory(payload: MemoryCreateIn, db: DbSession, ctx: WsCtx) -> MemoryOut:
    ctx.require("editor")
    row = memory.create(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        memory_type=payload.memory_type,
        scope_type=payload.scope_type,
        scope_id=payload.scope_id,
        title=payload.title,
        content=payload.content,
        confidence=payload.confidence,
        expires_at=payload.expires_at,
        provenance=payload.provenance,
    )
    return MemoryOut.model_validate(row)


@router.patch("/memories/{memory_id}", response_model=MemoryOut)
def update_memory(memory_id: uuid.UUID, payload: MemoryUpdateIn, db: DbSession, ctx: WsCtx) -> MemoryOut:
    ctx.require("editor")
    row = memory.update(
        db,
        workspace_id=ctx.workspace.id,
        memory_id=memory_id,
        user_id=ctx.user.id,
        changes=payload.model_dump(exclude_unset=True),
    )
    return MemoryOut.model_validate(row)


@router.post("/memories/{memory_id}/status", response_model=MemoryOut)
def change_memory_status(memory_id: uuid.UUID, payload: MemoryStatusIn, db: DbSession, ctx: WsCtx) -> MemoryOut:
    ctx.require("editor")
    row = memory.change_status(
        db,
        workspace_id=ctx.workspace.id,
        memory_id=memory_id,
        user_id=ctx.user.id,
        approval_status=payload.approval_status,
        expires_at=payload.expires_at,
    )
    return MemoryOut.model_validate(row)


@router.post("/memories/{memory_id}/archive", response_model=MemoryOut)
def archive_memory(memory_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> MemoryOut:
    ctx.require("editor")
    return MemoryOut.model_validate(memory.archive(db, workspace_id=ctx.workspace.id, memory_id=memory_id, user_id=ctx.user.id))
