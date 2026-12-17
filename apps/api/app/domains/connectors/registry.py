"""Connector registry: every external system CGOS is allowed to reach.

The registry is the allowlist. A connector that is not declared here cannot be used, no
matter what an Agent asks for. Enabling is a separate, per-workspace decision stored in
``workspaces.settings.connectors``; the deployment-level kill switch sits above both.

Adding a row is not enough to make a connector usable — opening one is a deliberate act
(ADR-0042 redline 7).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ConnectorSpec:
    key: str
    label: str
    # ``api`` = HTTP, ``mcp`` = third-party MCP server, ``cli`` = local command.
    # ``read`` says whether it can only fetch, never act on the outside world.
    kind: str
    read_only: bool
    # Off by default: enabling an external dependency should be an explicit choice.
    default_enabled: bool = False

CONNECTORS: dict[str, ConnectorSpec] = {
    "web_search": ConnectorSpec("web_search", "网页检索", kind="api", read_only=True, default_enabled=True),
    "weather": ConnectorSpec("weather", "天气", kind="api", read_only=True),
    "fx_rates": ConnectorSpec("fx_rates", "汇率", kind="api", read_only=True),
    # The board tool's own local endpoint (``esp32agent serve``): CGOS reads a phone's
    # state and screen over HTTP, it never speaks Bluetooth itself. Read-only for now —
    # acting on the phone (tap / swipe / type) is a separate, unreviewed decision
    # (see docs/task-plans/phone-agent-integration.md).
    "android_agent": ConnectorSpec("android_agent", "手机操作代理（ESP32）", kind="mcp", read_only=True),
}

def spec_for(key: str) -> ConnectorSpec | None:
    return CONNECTORS.get(key)

def is_registered(key: str) -> bool:
    return key in CONNECTORS
