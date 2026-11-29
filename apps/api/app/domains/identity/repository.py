"""Workspace repository — every query is workspace-scoped by construction."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domains.identity.models import Workspace, WorkspaceMember


def get_membership(db: Session, workspace_id: uuid.UUID, user_id: uuid.UUID) -> WorkspaceMember | None:
    return db.scalar(
        select(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user_id)
    )


def list_for_user(db: Session, user_id: uuid.UUID) -> list[tuple[Workspace, str]]:
    rows = db.execute(
        select(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user_id)
        .order_by(Workspace.created_at)
    ).all()
    return [(w, r) for w, r in rows]


def slug_exists(db: Session, slug: str) -> bool:
    return db.scalar(select(func.count()).select_from(Workspace).where(Workspace.slug == slug)) > 0


def add(db: Session, workspace: Workspace) -> Workspace:
    db.add(workspace)
    db.flush()
    return workspace


def add_member(db: Session, workspace_id: uuid.UUID, user_id: uuid.UUID, role: str) -> WorkspaceMember:
    member = WorkspaceMember(workspace_id=workspace_id, user_id=user_id, role=role)
    db.add(member)
    db.flush()
    return member
