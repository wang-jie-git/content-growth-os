"""Workspace-owned provider credentials: encryption, validation and lookup (ADR-0036).

This module is the only place allowed to decrypt a stored workspace API key. It fails
closed on a missing/wrong deployment secret, on an unvalidated base URL, and on any
attempt to use a secret from one workspace in another.
"""

from __future__ import annotations

import base64
import hashlib
import re
import uuid
from dataclasses import dataclass
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ValidationFailed
from app.domains.identity.models import WorkspaceProviderConnection
from app.domains.identity.workspace_provider_schemas import WorkspaceProviderConnectionIn

PROVIDER = "openai_compatible"
_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/+@-]{0,119}$")


@dataclass(frozen=True)
class WorkspaceProviderSpec:
    """Decrypted runtime connection. Never serialize this object to an API response."""

    workspace_id: uuid.UUID
    base_url: str
    api_key: str
    default_model: str
    fast_model: str


def _fernet(settings: Settings) -> Fernet:
    raw = settings.workspace_provider_secret_key.strip()
    if not raw:
        raise ValidationFailed(
            "工作区自建 Provider 未启用：部署环境尚未配置 WORKSPACE_PROVIDER_SECRET_KEY"
        )
    # Any operator-managed passphrase is accepted; SHA-256 derives a stable Fernet key
    # so rotating the passphrase is an explicit re-encryption operation, not a surprise.
    key = base64.urlsafe_b64encode(hashlib.sha256(raw.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_api_key(plaintext: str, settings: Settings) -> str:
    value = plaintext.strip()
    if not value:
        raise ValidationFailed("API key 不能为空")
    return _fernet(settings).encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_api_key(ciphertext: str, settings: Settings) -> str:
    try:
        return _fernet(settings).decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeError, ValueError) as exc:
        raise ValidationFailed(
            "工作区 Provider 凭据无法解密：请确认部署密钥未变更，或重新保存 API key"
        ) from exc


def validate_base_url(value: str, settings: Settings) -> str:
    raw = value.strip().rstrip("/")
    if not raw:
        raise ValidationFailed("Provider base URL 不能为空")
    parsed = urlsplit(raw)
    if parsed.username or parsed.password:
        raise ValidationFailed("Provider base URL 不能包含用户名或密码")
    if parsed.query or parsed.fragment:
        raise ValidationFailed("Provider base URL 不能包含 query 或 fragment")
    if ".." in parsed.path:
        raise ValidationFailed("Provider base URL 路径不合法")
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValidationFailed("Provider base URL 必须使用 http 或 https")
    if settings.app_env == "prod" and scheme != "https":
        raise ValidationFailed("生产环境只允许 https Provider base URL")
    host = parsed.hostname
    if not host:
        raise ValidationFailed("Provider base URL 缺少主机名")
    allowed = {
        item.strip().lower()
        for item in settings.workspace_provider_allowed_hosts.split(",")
        if item.strip()
    }
    if settings.app_env == "prod" and not allowed:
        raise ValidationFailed(
            "生产环境未配置 WORKSPACE_PROVIDER_ALLOWED_HOSTS，工作区自建 Provider 已失败关闭"
        )
    if allowed and host.lower() not in allowed:
        raise ValidationFailed("Provider 主机名不在部署允许清单内")
    return raw


def _validate_model(value: str, field: str) -> str:
    model = value.strip()
    if not _MODEL_RE.fullmatch(model):
        raise ValidationFailed(f"{field} 模型名无效")
    return model


def get_connection(db: Session, workspace_id: uuid.UUID) -> WorkspaceProviderConnection | None:
    return db.scalar(
        select(WorkspaceProviderConnection).where(
            WorkspaceProviderConnection.workspace_id == workspace_id
        )
    )


def save_connection(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: WorkspaceProviderConnectionIn,
    settings: Settings,
) -> WorkspaceProviderConnection:
    # Fail closed on writes too: saving non-secret fields without a working secret box
    # would leave the workspace with a connection it cannot execute later.
    _fernet(settings)
    base_url = validate_base_url(payload.base_url, settings)
    default_model = _validate_model(payload.default_model, "default")
    fast_model = _validate_model(payload.fast_model, "fast")
    existing = get_connection(db, workspace_id)

    incoming_key = payload.api_key.strip()
    if incoming_key:
        encrypted_api_key = encrypt_api_key(incoming_key, settings)
    elif existing is not None:
        encrypted_api_key = existing.encrypted_api_key
    else:
        raise ValidationFailed("首次配置工作区 Provider 必须提供 API key")
    if payload.enabled and not encrypted_api_key:
        raise ValidationFailed("启用工作区 Provider 前必须配置 API key")

    if existing is not None:
        existing.base_url = base_url
        existing.encrypted_api_key = encrypted_api_key
        existing.default_model = default_model
        existing.fast_model = fast_model
        existing.enabled = payload.enabled
        existing.updated_by = actor_id
        row = existing
    else:
        row = WorkspaceProviderConnection(
            workspace_id=workspace_id,
            provider=PROVIDER,
            base_url=base_url,
            encrypted_api_key=encrypted_api_key,
            default_model=default_model,
            fast_model=fast_model,
            enabled=payload.enabled,
            created_by=actor_id,
            updated_by=actor_id,
        )
        db.add(row)
    db.flush()
    return row


def remove_connection(db: Session, workspace_id: uuid.UUID) -> bool:
    row = get_connection(db, workspace_id)
    if row is None:
        return False
    db.delete(row)
    db.flush()
    return True


def active_spec(
    db: Session, workspace_id: uuid.UUID, settings: Settings
) -> WorkspaceProviderSpec | None:
    row = get_connection(db, workspace_id)
    if row is None or not row.enabled:
        return None
    return WorkspaceProviderSpec(
        workspace_id=workspace_id,
        base_url=validate_base_url(row.base_url, settings),
        api_key=decrypt_api_key(row.encrypted_api_key, settings),
        default_model=_validate_model(row.default_model, "default"),
        fast_model=_validate_model(row.fast_model, "fast"),
    )
