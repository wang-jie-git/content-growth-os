"""Identity & workspace services: business rules live here, not in routes."""

from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.email import send_password_reset_email
from app.core.errors import Conflict, Forbidden, NotFound, Unauthorized, ValidationFailed
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_claims,
    hash_password,
    verify_password,
)
from app.domains import audit
from app.domains.audit import record as record_audit
from app.domains.identity import repository as repo
from app.domains.identity.models import AuditEvent, PasswordResetToken, RefreshToken, User, Workspace, WorkspaceMember
from app.domains.identity.schemas import TokenPair

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(name: str) -> str:
    base = _SLUG_RE.sub("-", name.lower()).strip("-") or "workspace"
    return base[:48]


def _unique_slug(db: Session, name: str) -> str:
    base = _slugify(name)
    slug, n = base, 1
    while repo.slug_exists(db, slug):
        n += 1
        slug = f"{base}-{n}"
    return slug


def register(
    db: Session, *, email: str, password: str, display_name: str | None, workspace_name: str | None
) -> tuple[User, Workspace, TokenPair]:
    email = email.strip().lower()
    if db.scalar(select(func.count()).select_from(User).where(User.email == email)):
        raise Conflict("该邮箱已注册")
    user = User(email=email, password_hash=hash_password(password), display_name=display_name)
    db.add(user)
    db.flush()

    ws_name = workspace_name or f"{display_name or email.split('@')[0]} 的内容工作区"
    workspace = Workspace(name=ws_name, slug=_unique_slug(db, ws_name))
    repo.add(db, workspace)
    repo.add_member(db, workspace.id, user.id, "owner")
    record_audit(
        db,
        workspace_id=workspace.id,
        action="workspace.created",
        entity_type="workspace",
        entity_id=workspace.id,
        actor_user_id=user.id,
    )
    db.commit()
    return user, workspace, _issue_tokens(db, user)


def login(db: Session, *, email: str, password: str) -> tuple[User, TokenPair]:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not verify_password(password, user.password_hash):
        raise Unauthorized("邮箱或密码错误")
    if not user.is_active:
        raise Unauthorized("账号已停用")
    user.last_login_at = datetime.now(UTC)
    db.commit()
    return user, _issue_tokens(db, user)


def _issue_tokens(db: Session, user: User) -> TokenPair:
    s = get_settings()
    refresh = create_refresh_token(user.id)
    claims = decode_claims(refresh, "refresh")
    db.add(
        RefreshToken(
            user_id=user.id,
            jti=claims.jti,
            expires_at=datetime.now(UTC) + timedelta(days=s.refresh_token_ttl_days),
        )
    )
    db.commit()
    return TokenPair(
        access_token=create_access_token(user.id),
        refresh_token=refresh,
        expires_in=s.access_token_ttl_minutes * 60,
    )


def refresh(db: Session, *, refresh_token: str) -> TokenPair:
    """Rotating refresh: the presented token is revoked and a new pair is issued."""
    claims = decode_claims(refresh_token, "refresh")
    row = db.scalar(select(RefreshToken).where(RefreshToken.jti == claims.jti))
    if row is None or row.revoked_at is not None:
        raise Unauthorized("刷新令牌已失效，请重新登录")
    if row.expires_at < datetime.now(UTC):
        raise Unauthorized("刷新令牌已过期")
    row.revoked_at = datetime.now(UTC)
    user = db.get(User, claims.user_id)
    if user is None or not user.is_active:
        raise Unauthorized("用户不存在或已停用")
    db.commit()
    return _issue_tokens(db, user)


def logout(db: Session, *, refresh_token: str) -> None:
    try:
        claims = decode_claims(refresh_token, "refresh")
    except Unauthorized:
        return
    row = db.scalar(select(RefreshToken).where(RefreshToken.jti == claims.jti))
    if row and row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        db.commit()


def _hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def request_password_reset(db: Session, *, email: str) -> None:
    """Create a single-use reset token and write its redelivery link to the audit trail.

    Outbound email is deployment-owned. The token hash is stored; the plaintext is only
    present in the returned development link and is never persisted.
    """
    normalized = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized))
    if user is None or not user.is_active:
        return
    memberships = repo.list_for_user(db, user.id)
    if not memberships:
        return
    workspace_id = memberships[0][0].id
    old = db.scalars(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
    ).all()
    for row in old:
        row.used_at = datetime.now(UTC)
    token = secrets.token_urlsafe(32)
    row = PasswordResetToken(
        user_id=user.id,
        workspace_id=workspace_id,
        token_hash=_hash_reset_token(token),
        expires_at=datetime.now(UTC) + timedelta(minutes=get_settings().password_reset_ttl_minutes),
    )
    db.add(row)
    db.commit()
    base = get_settings().password_reset_base_url.rstrip("/")
    link = f"{base}?token={token}"
    send_password_reset_email(to_email=normalized, link=link)
    record_audit(
        db,
        workspace_id=workspace_id,
        action="account.password_reset_requested",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        metadata={"channel": "email"},
    )
    db.commit()


def _revoke_refresh_tokens(db: Session, *, user_id: uuid.UUID) -> None:
    rows = db.scalars(select(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))).all()
    for row in rows:
        row.revoked_at = datetime.now(UTC)


def _audit_credential_change(db: Session, *, user: User, action: str) -> None:
    memberships = repo.list_for_user(db, user.id)
    if not memberships:
        return
    record_audit(
        db,
        workspace_id=memberships[0][0].id,
        action=action,
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        metadata={"channel": "password"},
    )


def reset_password(db: Session, *, token: str, new_password: str) -> None:
    token_hash = _hash_reset_token(token)
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash))
    if row is None or row.used_at is not None or row.expires_at < datetime.now(UTC):
        raise ValidationFailed("重置链接无效或已过期")
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise ValidationFailed("重置链接无效或已过期")
    user.password_hash = hash_password(new_password)
    row.used_at = datetime.now(UTC)
    _revoke_refresh_tokens(db, user_id=user.id)
    _audit_credential_change(db, user=user, action="account.password_reset")
    db.commit()


def change_password(db: Session, *, user: User, current_password: str, new_password: str) -> None:
    if not verify_password(current_password, user.password_hash):
        raise Unauthorized("当前密码错误")
    if verify_password(new_password, user.password_hash):
        raise Conflict("新密码不能与当前密码相同")
    user.password_hash = hash_password(new_password)
    _revoke_refresh_tokens(db, user_id=user.id)
    _audit_credential_change(db, user=user, action="account.password_changed")
    db.commit()


def me(db: Session, user: User) -> dict:
    memberships = repo.list_for_user(db, user.id)
    return {
        "user": user,
        "memberships": [{"workspace": w, "role": r} for w, r in memberships],
    }


def patch_profile(db: Session, *, user: User, display_name: str | None) -> User:
    """Update the account display name. Blank values are stored as null, not ""."""
    cleaned = display_name.strip() if display_name is not None else None
    user.display_name = cleaned or None
    db.commit()
    db.refresh(user)
    return user


def list_audit_events(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    entity_type: str | None = None,
    action: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[AuditEvent]:
    clauses = [AuditEvent.workspace_id == workspace_id]
    if entity_type:
        clauses.append(AuditEvent.entity_type == entity_type)
    if action:
        clauses.append(AuditEvent.action == action)
    stmt = (
        select(AuditEvent)
        .where(*clauses)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def count_audit_events(
    db: Session, workspace_id: uuid.UUID, *, entity_type: str | None = None, action: str | None = None
) -> int:
    clauses = [AuditEvent.workspace_id == workspace_id]
    if entity_type:
        clauses.append(AuditEvent.entity_type == entity_type)
    if action:
        clauses.append(AuditEvent.action == action)
    return int(db.scalar(select(func.count()).select_from(AuditEvent).where(*clauses)) or 0)


def create_workspace(db: Session, user: User, *, name: str, timezone: str) -> tuple[Workspace, str]:
    workspace = Workspace(name=name, slug=_unique_slug(db, name), timezone=timezone)
    repo.add(db, workspace)
    repo.add_member(db, workspace.id, user.id, "owner")
    record_audit(
        db,
        workspace_id=workspace.id,
        action="workspace.created",
        entity_type="workspace",
        entity_id=workspace.id,
        actor_user_id=user.id,
    )
    db.commit()
    return workspace, "owner"


def patch_workspace(
    db: Session, *, workspace: Workspace, member: WorkspaceMember, name: str | None, timezone: str | None
) -> Workspace:
    if member.role not in ("owner", "admin"):
        raise Forbidden("只有 owner/admin 可以修改工作区设置")
    changed: dict[str, object] = {}
    if name is not None and name != workspace.name:
        changed["name"] = {"from": workspace.name, "to": name}
        workspace.name = name
    if timezone is not None and timezone != workspace.timezone:
        changed["timezone"] = {"from": workspace.timezone, "to": timezone}
        workspace.timezone = timezone
    if changed:
        record_audit(
            db,
            workspace_id=workspace.id,
            action="workspace.updated",
            entity_type="workspace",
            entity_id=workspace.id,
            actor_user_id=member.user_id,
            metadata=changed,
        )
    db.commit()
    return workspace


def list_members(db: Session, workspace_id: uuid.UUID) -> list[tuple[WorkspaceMember, User]]:
    rows = db.execute(
        select(WorkspaceMember, User)
        .join(User, User.id == WorkspaceMember.user_id)
        .where(WorkspaceMember.workspace_id == workspace_id)
        .order_by(WorkspaceMember.created_at)
    ).all()
    return [(m, u) for m, u in rows]


_ASSIGNABLE_ROLES = {"admin", "editor", "viewer"}


def add_member(
    db: Session, *, workspace: Workspace, actor: WorkspaceMember, email: str, role: str
) -> tuple[WorkspaceMember, User]:
    """Add an already-registered account. Invitations/outbound email are not implemented."""
    if actor.role not in ("owner", "admin"):
        raise Forbidden("需要 admin 及以上权限")
    if role not in _ASSIGNABLE_ROLES:
        raise ValidationFailed("可分配角色仅为 admin、editor 或 viewer", details={"allowed": sorted(_ASSIGNABLE_ROLES)})
    if actor.role == "admin" and role == "admin":
        raise Forbidden("仅 owner 可以授予 admin 角色")
    email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        raise NotFound("该邮箱尚未注册，请先让成员自行注册")
    if not user.is_active:
        raise ValidationFailed("该账号已停用")
    if db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.user_id == user.id,
        )
    ):
        raise Conflict("该用户已是工作区成员")
    member = WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role=role)
    db.add(member)
    db.flush()
    record_audit(
        db,
        workspace_id=workspace.id,
        action="member.added",
        entity_type="workspace_member",
        entity_id=member.id,
        actor_user_id=actor.user_id,
        metadata={"user_id": str(user.id), "email": user.email, "role": role},
    )
    db.commit()
    return member, user


def patch_member(
    db: Session, *, workspace: Workspace, actor: WorkspaceMember, target_user_id: uuid.UUID, role: str
) -> tuple[WorkspaceMember, User]:
    if actor.role not in ("owner", "admin"):
        raise Forbidden("需要 admin 及以上权限")
    if role not in _ASSIGNABLE_ROLES:
        raise ValidationFailed("可分配角色仅为 admin、editor 或 viewer", details={"allowed": sorted(_ASSIGNABLE_ROLES)})
    member = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.user_id == target_user_id,
        )
    )
    if member is None:
        raise NotFound("工作区成员不存在")
    if member.role == "owner":
        raise Forbidden("工作区 owner 角色不能通过此接口变更")
    if actor.role == "admin" and member.role == "admin":
        raise Forbidden("仅 owner 可以变更 admin 角色")
    if actor.role == "admin" and role == "admin":
        raise Forbidden("仅 owner 可以授予 admin 角色")
    user = db.get(User, target_user_id)
    if user is None:
        raise NotFound("用户不存在")
    previous = member.role
    member.role = role
    record_audit(
        db,
        workspace_id=workspace.id,
        action="member.role_changed",
        entity_type="workspace_member",
        entity_id=member.id,
        actor_user_id=actor.user_id,
        metadata={"user_id": str(user.id), "email": user.email, "from": previous, "to": role},
    )
    db.commit()
    return member, user


def get_workspace_or_404(db: Session, workspace_id: uuid.UUID, user_id: uuid.UUID) -> tuple[Workspace, WorkspaceMember]:
    member = repo.get_membership(db, workspace_id, user_id)
    workspace = db.get(Workspace, workspace_id)
    if member is None or workspace is None:
        raise NotFound("工作区不存在")
    return workspace, member


__all__ = [
    "add_member",
    "audit",
    "count_audit_events",
    "create_workspace",
    "get_workspace_or_404",
    "list_audit_events",
    "list_members",
    "login",
    "logout",
    "me",
    "patch_member",
    "patch_profile",
    "patch_workspace",
    "refresh",
    "register",
]
