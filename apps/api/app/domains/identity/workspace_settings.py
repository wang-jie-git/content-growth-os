"""Versioned workspace settings (ADR-0042 redline 13).

`workspaces.settings` is plain JSONB: Postgres validates nothing about its shape. Values
written today may be read by code a year from now, so each managed subset carries a
schema version. Reading an unknown (newer) version fails loudly with a migration hint
instead of being silently interpreted as the current shape.

Validation of individual values already lives with their readers (`resolve_routing`
rejects bad model names, `AiBudgetConfig` rejects impossible budgets). This module only
owns the version marker — it is deliberately not another validation layer.
"""

from __future__ import annotations

from typing import Any

from app.core.errors import ValidationFailed

SETTINGS_SCHEMA_VERSION = 1
VERSION_KEY = "_schema_version"

def read_version(settings: dict[str, Any] | None) -> int:
    """Absent marker means version 1: rows written before versioning existed."""
    raw = (settings or {}).get(VERSION_KEY)
    if raw is None:
        return 1
    if not isinstance(raw, int) or isinstance(raw, bool):
        raise ValidationFailed(f"工作区设置的 {VERSION_KEY} 不是整数，拒绝按当前格式解读")
    return raw

def assert_supported(settings: dict[str, Any] | None) -> None:
    """Refuse to read a version this build does not know, and say what to do."""
    version = read_version(settings)
    if version > SETTINGS_SCHEMA_VERSION:
        raise ValidationFailed(
            f"工作区设置版本 {version} 高于本版本支持的 {SETTINGS_SCHEMA_VERSION}；"
            "请升级后再读取，拒绝按旧格式静默解读"
        )

def write_key(workspace: Any, key: str, value: Any) -> None:
    """Replace one managed subset, preserving the others and stamping the version.

    Copy-then-assign (never mutate) so SQLAlchemy sees a new object and no caller's
    cached dict changes under them.
    """
    current = dict(workspace.settings or {})
    assert_supported(current)
    current[key] = value
    current[VERSION_KEY] = SETTINGS_SCHEMA_VERSION
    workspace.settings = current
