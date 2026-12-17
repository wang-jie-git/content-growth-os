"""Connector visibility and a guarded trial run.

The trial endpoint exists so an operator can prove a connector works before wiring it into
an Agent. It returns the same ``ConnectorResult`` shape the runtime uses, including the
failure kinds, so "it did not work" is never confused with "it returned nothing".
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core.dependencies import DbSession, WsCtx
from app.core.errors import NotFound
from app.domains.connectors import policy, runner
from app.domains.connectors.registry import is_registered
from app.domains.identity import workspace_settings

router = APIRouter(prefix="/workspaces/{workspace_id}/connectors", tags=["connectors"])

class ConnectorOut(BaseModel):
    key: str
    label: str
    kind: str
    read_only: bool
    enabled: bool
    breaker_open: bool
    kill_switch: bool

class TryIn(BaseModel):
    params: dict[str, Any] = Field(default_factory=dict)

class ToggleIn(BaseModel):
    enabled: bool

@router.get("", response_model=list[ConnectorOut])
def list_connectors(ctx: WsCtx) -> list[ConnectorOut]:
    return [ConnectorOut(**row) for row in policy.resolve_connectors(ctx.workspace)]

@router.post("/{connector}/try")
def try_connector(connector: str, payload: TryIn, ctx: WsCtx, db: DbSession) -> dict[str, Any]:
    """Run one guarded fetch. Requires editor+ so a viewer cannot spend outward quota."""
    ctx.require("editor")
    return runner.run(ctx.workspace, connector, payload.params).as_dict()

@router.put("/{connector}", response_model=ConnectorOut)
def set_enabled(connector: str, payload: ToggleIn, ctx: WsCtx, db: DbSession) -> ConnectorOut:
    """Open or close one connector. Owner/admin only: this decides what leaves the building."""
    ctx.require("admin")
    if not is_registered(connector):
        raise NotFound(f"未注册的连接器：{connector}")
    current = dict((ctx.workspace.settings or {}).get(policy.SETTINGS_KEY) or {})
    entry = current.get(connector)
    entry = dict(entry) if isinstance(entry, dict) else {}
    entry["enabled"] = payload.enabled
    current[connector] = entry
    workspace_settings.write_key(ctx.workspace, policy.SETTINGS_KEY, current)
    db.commit()
    row = next(r for r in policy.resolve_connectors(ctx.workspace) if r["key"] == connector)
    return ConnectorOut(**row)
