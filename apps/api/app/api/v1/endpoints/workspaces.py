"""Workspace endpoints. Every route is scoped to /workspaces/{workspace_id}."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, status
from pydantic import BaseModel

from app.api.envelopes import Page
from app.core.dependencies import CurrentUser, DbSession, WsCtx
from app.domains.identity import repository as repo
from app.domains.identity import service
from app.domains.identity.schemas import (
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


@router.get("/{workspace_id}/members", response_model=Page[MemberOut])
def list_members(db: DbSession, ctx: WsCtx) -> Page[MemberOut]:
    rows = service.list_members(db, ctx.workspace.id)
    items = [MemberOut(user_id=u.id, email=u.email, display_name=u.display_name, role=m.role) for m, u in rows]
    return Page(items=items, total=len(items))
