"""Connector guard: kill switch, per-connector enable, and circuit breaking.

Three independent gates, checked in this order:

1. **Kill switch** (deployment env). Stops every outward action at once and does not
   depend on the database, so it still works when the data layer is the thing misbehaving.
2. **Per-connector enable** (workspace setting). Opening one external dependency must not
   silently open the rest.
3. **Circuit breaker** (process memory). Repeated failures stop hammering a broken service
   and let everything local keep working.

Blocking a connector never blocks local reads and writes: that separation is the whole
point (ADR-0042 redline 7).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from app.core.config import get_settings
from app.domains.connectors.registry import CONNECTORS, spec_for

SETTINGS_KEY = "connectors"

class ConnectorBlocked(Exception):
    """A connector refused to run. ``code`` is stable for callers to branch on."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        self.code = code
        self.details = details or {}
        super().__init__(message)

@dataclass
class CircuitBreaker:
    """One breaker per connector. Opens after consecutive failures, then half-closes."""

    failure_threshold: int = 3
    failures: int = 0
    opened_at: float | None = None

    def blocked(self, cooldown_seconds: int, *, now: float | None = None) -> bool:
        if self.opened_at is None:
            return False
        moment = now if now is not None else time.monotonic()
        if moment - self.opened_at < cooldown_seconds:
            return True
        # Cooldown elapsed: allow one probe through.
        self.opened_at = None
        self.failures = 0
        return False

    def record(self, ok: bool, *, now: float | None = None) -> None:
        if ok:
            self.failures = 0
            self.opened_at = None
            return
        self.failures += 1
        if self.failures >= self.failure_threshold and self.opened_at is None:
            self.opened_at = now if now is not None else time.monotonic()

@dataclass
class _Breakers:
    items: dict[str, CircuitBreaker] = field(default_factory=dict)

    def for_key(self, key: str) -> CircuitBreaker:
        return self.items.setdefault(key, CircuitBreaker())

    def reset(self, key: str | None = None) -> None:
        if key is None:
            self.items.clear()
        else:
            self.items.pop(key, None)

_breakers = _Breakers()

def breaker_for(key: str) -> CircuitBreaker:
    return _breakers.for_key(key)

def reset_breakers(key: str | None = None) -> None:
    """Test/deployment hook: clear breaker state (e.g. after fixing a broken credential)."""
    _breakers.reset(key)

def resolve_connectors(workspace: Any) -> list[dict[str, Any]]:
    """Every registered connector with its effective state, for UI and diagnostics."""
    stored = (getattr(workspace, "settings", None) or {}).get(SETTINGS_KEY)
    stored = stored if isinstance(stored, dict) else {}
    s = get_settings()
    out: list[dict[str, Any]] = []
    for key, spec in CONNECTORS.items():
        entry = stored.get(key)
        entry = entry if isinstance(entry, dict) else {}
        enabled = entry.get("enabled", spec.default_enabled)
        out.append(
            {
                "key": key,
                "label": spec.label,
                "kind": spec.kind,
                "read_only": spec.read_only,
                "enabled": bool(enabled),
                "default_base_url": spec.default_base_url,
                "breaker_open": breaker_for(key).opened_at is not None,
                "kill_switch": bool(s.connectors_kill_switch),
            }
        )
    return out

def is_enabled(workspace: Any, key: str) -> bool:
    for row in resolve_connectors(workspace):
        if row["key"] == key:
            return bool(row["enabled"])
    return False

def assert_allowed(workspace: Any, key: str) -> None:
    """Raise ConnectorBlocked unless this connector may run right now."""
    s = get_settings()
    if s.connectors_kill_switch:
        raise ConnectorBlocked(
            "CONNECTORS_KILL_SWITCH",
            "所有外部连接器已被部署级急停关闭；本地画板与数据不受影响",
        )
    spec = spec_for(key)
    if spec is None:
        raise ConnectorBlocked("CONNECTOR_UNKNOWN", f"未注册的连接器：{key}")
    stored = (getattr(workspace, "settings", None) or {}).get(SETTINGS_KEY)
    stored = stored if isinstance(stored, dict) else {}
    entry = stored.get(key)
    entry = entry if isinstance(entry, dict) else {}
    if not entry.get("enabled", spec.default_enabled):
        raise ConnectorBlocked(
            "CONNECTOR_DISABLED",
            f"连接器「{spec.label}」未启用；请在设置里显式开启",
            {"key": key},
        )
    if breaker_for(key).blocked(s.connector_breaker_cooldown_seconds):
        raise ConnectorBlocked(
            "CONNECTOR_BREAKER_OPEN",
            f"连接器「{spec.label}」连续失败已熔断，冷却后可重试；本地功能不受影响",
            {"key": key, "cooldown_seconds": s.connector_breaker_cooldown_seconds},
        )
