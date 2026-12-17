"""Connector configuration: non-secret settings in JSONB, the key encrypted on its own.

Mirrors ADR-0036: ``Workspace.settings`` never holds a secret, so an API key lives in
``connector_secrets`` and is only ever returned as ``has_api_key: true``.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import String, Text, UniqueConstraint, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.config import Settings, get_settings
from app.core.errors import ValidationFailed
from app.db.base import Base, TimestampMixin, fk, uuid_pk
from app.domains.connectors.registry import spec_for
from app.domains.identity.workspace_provider import decrypt_api_key, encrypt_api_key
from app.domains.identity.workspace_settings import write_key

SETTINGS_KEY = "connectors"

class ConnectorSecret(Base, TimestampMixin):
    __tablename__ = "connector_secrets"
    __table_args__ = (UniqueConstraint("workspace_id", "connector_key", name="uq_connector_secret_target"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    connector_key: Mapped[str] = mapped_column(String(48), nullable=False)
    encrypted_api_key: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    updated_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")

def _entry(workspace: Any, key: str) -> dict[str, Any]:
    stored = (getattr(workspace, "settings", None) or {}).get(SETTINGS_KEY)
    stored = stored if isinstance(stored, dict) else {}
    entry = stored.get(key)
    return dict(entry) if isinstance(entry, dict) else {}

def get_entry(workspace: Any, key: str) -> dict[str, Any]:
    return _entry(workspace, key)

def weather_params_with_saved_location(entry: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Fill coordinates from the saved location only when the caller gave none.

    The fallback is the operator's own chosen place. Nothing here guesses a city, and an
    explicit coordinate in ``params`` always wins.
    """
    resolved = dict(params)
    if "latitude" in resolved and "longitude" in resolved:
        return resolved
    saved = entry.get("location")
    if isinstance(saved, dict):
        resolved.setdefault("latitude", saved.get("latitude"))
        resolved.setdefault("longitude", saved.get("longitude"))
    return resolved

def get_secret(db: Session, workspace_id: uuid.UUID, key: str, settings: Settings | None = None) -> str | None:
    row = db.scalar(
        select(ConnectorSecret).where(
            ConnectorSecret.workspace_id == workspace_id, ConnectorSecret.connector_key == key
        )
    )
    if row is None:
        return None
    return decrypt_api_key(row.encrypted_api_key, settings or get_settings())

def has_secret(db: Session, workspace_id: uuid.UUID, key: str) -> bool:
    return (
        db.scalar(
            select(ConnectorSecret.id).where(
                ConnectorSecret.workspace_id == workspace_id, ConnectorSecret.connector_key == key
            )
        )
        is not None
    )

def save(
    db: Session,
    *,
    workspace: Any,
    key: str,
    user_id: uuid.UUID,
    enabled: bool | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    location: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> None:
    """Write one connector's configuration. An empty ``api_key`` keeps the stored key."""
    if spec_for(key) is None:
        raise ValidationFailed(f"未注册的连接器：{key}")

    entry = _entry(workspace, key)
    if enabled is not None:
        entry["enabled"] = bool(enabled)
    if base_url is not None:
        cleaned = base_url.strip()
        if cleaned and not cleaned.startswith(("https://", "http://")):
            raise ValidationFailed("base URL 必须以 http:// 或 https:// 开头")
        entry["base_url"] = cleaned or None
    if location is not None:
        entry["location"] = _clean_location(location)

    current = dict((getattr(workspace, "settings", None) or {}).get(SETTINGS_KEY) or {})
    current[key] = entry
    write_key(workspace, SETTINGS_KEY, current)

    if api_key is not None:
        trimmed = api_key.strip()
        if trimmed:
            ciphertext = encrypt_api_key(trimmed, settings or get_settings())
            row = db.scalar(
                select(ConnectorSecret).where(
                    ConnectorSecret.workspace_id == workspace.id, ConnectorSecret.connector_key == key
                )
            )
            if row is None:
                db.add(
                    ConnectorSecret(
                        workspace_id=workspace.id,
                        connector_key=key,
                        encrypted_api_key=ciphertext,
                        created_by=user_id,
                        updated_by=user_id,
                    )
                )
            else:
                row.encrypted_api_key = ciphertext
                row.updated_by = user_id
        elif trimmed == "" and api_key is not None:
            # Explicit empty string means "remove the stored key".
            row = db.scalar(
                select(ConnectorSecret).where(
                    ConnectorSecret.workspace_id == workspace.id, ConnectorSecret.connector_key == key
                )
            )
            if row is not None:
                db.delete(row)

def _clean_location(location: dict[str, Any]) -> dict[str, Any]:
    lat = location.get("latitude")
    lon = location.get("longitude")
    if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        raise ValidationFailed("位置需要数字类型的 latitude / longitude")
    if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
        raise ValidationFailed("纬度需在 -90~90、经度需在 -180~180")
    cleaned: dict[str, Any] = {"latitude": float(lat), "longitude": float(lon)}
    name = location.get("name")
    if isinstance(name, str) and name.strip():
        cleaned["name"] = name.strip()[:80]
    return cleaned
