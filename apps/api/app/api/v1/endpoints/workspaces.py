"""Workspace endpoints. Every route is scoped to /workspaces/{workspace_id}."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from app.api.envelopes import Page
from app.api.pagination import Pagination, pagination
from app.core.dependencies import CurrentUser, DbSession, WsCtx
from app.domains.identity import repository as repo
from app.domains.identity import service
from app.domains.identity.schemas import (
    AuditEventOut,
    MembershipOut,
    WorkspaceCreate,
    WorkspaceOut,
    WorkspacePatch,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str | None
    role: str


class MemberCreate(BaseModel):
    email: str
    role: str


class MemberPatch(BaseModel):
    role: str


@router.get("", response_model=Page[MembershipOut])
def list_workspaces(db: DbSession, user: CurrentUser) -> Page[MembershipOut]:
    rows = repo.list_for_user(db, user.id)
    items = [MembershipOut(workspace=WorkspaceOut.model_validate(w), role=r) for w, r in rows]
    return Page(items=items, total=len(items))


@router.post("", response_model=MembershipOut, status_code=status.HTTP_201_CREATED)
def create_workspace(payload: WorkspaceCreate, db: DbSession, user: CurrentUser) -> MembershipOut:
    workspace, role = service.create_workspace(db, user, name=payload.name, timezone=payload.timezone)
    return MembershipOut(workspace=WorkspaceOut.model_validate(workspace), role=role)


@router.get("/{workspace_id}", response_model=WorkspaceOut)
def get_workspace(ctx: WsCtx) -> WorkspaceOut:
    return WorkspaceOut.model_validate(ctx.workspace)


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
def patch_workspace(payload: WorkspacePatch, db: DbSession, ctx: WsCtx) -> WorkspaceOut:
    workspace = service.patch_workspace(
        db,
        workspace=ctx.workspace,
        member=ctx.member,
        name=payload.name,
        timezone=payload.timezone,
    )
    return WorkspaceOut.model_validate(workspace)


@router.get("/{workspace_id}/export")
def export_workspace(db: DbSession, ctx: WsCtx) -> Response:
    """Download this workspace's business data. Never includes credentials or file bytes."""
    ctx.require("admin")
    from app.domains.export.service import build_workspace_export

    payload, counts = build_workspace_export(db, workspace=ctx.workspace, user_id=ctx.user.id)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    filename = f"content-growth-os-export-{ctx.workspace.slug}-{stamp}.json"
    disposition = f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(filename)}"
    return Response(
        content=json.dumps(payload, ensure_ascii=False, indent=2),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": disposition, "X-Export-Counts": json.dumps(counts, separators=(",", ":"))},
    )


@router.get("/{workspace_id}/members", response_model=Page[MemberOut])
def list_members(db: DbSession, ctx: WsCtx) -> Page[MemberOut]:
    # Member emails are an admin surface; every other workspace member may not need them.
    ctx.require("admin")
    rows = service.list_members(db, ctx.workspace.id)
    items = [MemberOut(user_id=u.id, email=u.email, display_name=u.display_name, role=m.role) for m, u in rows]
    return Page(items=items, total=len(items))


@router.post("/{workspace_id}/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def add_member(payload: MemberCreate, db: DbSession, ctx: WsCtx) -> MemberOut:
    member, user = service.add_member(
        db,
        workspace=ctx.workspace,
        actor=ctx.member,
        email=payload.email,
        role=payload.role,
    )
    return MemberOut(user_id=user.id, email=user.email, display_name=user.display_name, role=member.role)


@router.patch("/{workspace_id}/members/{user_id}", response_model=MemberOut)
def patch_member(user_id: uuid.UUID, payload: MemberPatch, db: DbSession, ctx: WsCtx) -> MemberOut:
    member, user = service.patch_member(
        db,
        workspace=ctx.workspace,
        actor=ctx.member,
        target_user_id=user_id,
        role=payload.role,
    )
    return MemberOut(user_id=user.id, email=user.email, display_name=user.display_name, role=member.role)


@router.get("/{workspace_id}/audit-events", response_model=Page[AuditEventOut])
def list_audit_events(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    entity_type: str | None = None,
    action: str | None = None,
) -> Page[AuditEventOut]:
    """Workspace audit trail. Read-only and admin-only: it contains other members' activity."""
    ctx.require("admin")
    items = service.list_audit_events(
        db,
        ctx.workspace.id,
        entity_type=entity_type,
        action=action,
        limit=page.limit,
        offset=page.offset,
    )
    total = service.count_audit_events(db, ctx.workspace.id, entity_type=entity_type, action=action)
    return Page(
        items=[
            AuditEventOut(
                id=e.id,
                actor_user_id=e.actor_user_id,
                actor_kind=e.actor_kind,
                action=e.action,
                entity_type=e.entity_type,
                entity_id=e.entity_id,
                metadata=e.metadata_ or {},
                created_at=e.created_at,
            )
            for e in items
        ],
        total=total,
        next_cursor=page.next_cursor(total),
    )
