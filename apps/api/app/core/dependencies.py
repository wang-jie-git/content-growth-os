"""Request dependencies: DB session, current user, workspace scope, role checks."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Forbidden, NotFound, Unauthorized
from app.core.security import decode_token
from app.db.session import get_session
from app.domains.identity.models import User, Workspace, WorkspaceMember

DbSession = Annotated[Session, Depends(get_session)]

ROLE_RANK = {"viewer": 1, "editor": 2, "admin": 3, "owner": 4}


def _bearer(request: Request) -> str:
    header = request.headers.get("Authorization", "")
    if not header.lower().startswith("bearer "):
        raise Unauthorized("缺少 Bearer 令牌")
    return header[7:].strip()


def get_current_user(request: Request, db: DbSession) -> User:
    user_id = decode_token(_bearer(request), "access")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise Unauthorized("用户不存在或已被停用")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


@dataclass
class WorkspaceContext:
    workspace: Workspace
    member: WorkspaceMember
    user: User

    @property
    def role(self) -> str:
        return self.member.role

    def require(self, minimum: str) -> None:
        if ROLE_RANK[self.member.role] < ROLE_RANK[minimum]:
            raise Forbidden(f"需要 {minimum} 及以上权限，当前为 {self.member.role}")


def get_workspace_context(
    workspace_id: uuid.UUID,
    db: DbSession,
    user: CurrentUser,
    x_workspace_id: Annotated[str | None, Header(alias="X-Workspace-Id")] = None,
) -> WorkspaceContext:
    """Path param wins; header is only a convenience for the SPA and is equally validated."""
    if x_workspace_id and x_workspace_id != str(workspace_id):
        raise Forbidden("路径工作区与请求头工作区不一致")
    member = db.scalar(
        select(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user.id)
    )
    if member is None:
        # Do not leak existence of other workspaces.
        raise NotFound("工作区不存在")
    workspace = db.get(Workspace, workspace_id)
    if workspace is None:
        raise NotFound("工作区不存在")
    return WorkspaceContext(workspace=workspace, member=member, user=user)


WsCtx = Annotated[WorkspaceContext, Depends(get_workspace_context)]
