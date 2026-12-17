"""Run a connector: guard first, then adapt, then record the outcome on the breaker.

Order matters. The guard runs before any network call, so a disabled or killed connector
costs nothing. The breaker is fed with the real outcome, so repeated provider failures
stop hammering a broken service.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.core.config import get_settings
from app.domains.connectors import policy
from app.domains.connectors.adapters import ADAPTERS, HttpGet
from app.domains.connectors.policy import ConnectorBlocked
from app.domains.connectors.result import ConnectorResult, failure


def run(
    workspace: Any,
    connector: str,
    params: dict[str, Any] | None = None,
    *,
    http_get: HttpGet | None = None,
) -> ConnectorResult:
    """Guarded connector call. Never raises for an expected failure — returns it."""
    try:
        policy.assert_allowed(workspace, connector)
    except ConnectorBlocked as exc:
        return failure(connector, error_kind="blocked", message=str(exc))

    adapter = ADAPTERS.get(connector)
    if adapter is None:
        # Registered but not implemented yet: say so instead of pretending success.
        return failure(connector, error_kind="unavailable", message=f"连接器「{connector}」尚未实现适配器")

    result = adapter(params or {}, http_get=http_get)
    cooldown = get_settings().connector_breaker_cooldown_seconds
    policy.breaker_for(connector).record(result.ok, now=None)
    if not result.ok and cooldown <= 0:  # pragma: no cover - defensive
        policy.reset_breakers(connector)
    return result

def guarded_adapter(connector: str) -> Callable[..., ConnectorResult]:
    """Convenience for callers that already hold an adapter reference."""
    if connector not in ADAPTERS:
        raise KeyError(connector)
    return ADAPTERS[connector]
