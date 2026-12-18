from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core.dependencies import DbSession, WsCtx
from app.core.errors import NotFound
from app.domains.connectors import config as connector_config
from app.domains.connectors import policy, runner
from app.domains.connectors.adapters import MAX_FORECAST_DAYS, fetch_weather_forecast, geocode
from app.domains.connectors.registry import is_registered
from app.domains.connectors.workbench_sources import preview_brand_sources

router = APIRouter(prefix="/workspaces/{workspace_id}/connectors", tags=["connectors"])

class ConnectorOut(BaseModel):
    key: str
    label: str
    kind: str
    read_only: bool
    enabled: bool
    breaker_open: bool
    kill_switch: bool
    base_url: str | None = None
    # What a blank address will actually use; the UI shows it as the placeholder so one
    # connector's endpoint cannot be displayed on another connector's card.
    default_base_url: str | None = None
    has_api_key: bool = False
    location: dict[str, Any] | None = None

class TryIn(BaseModel):
    params: dict[str, Any] = Field(default_factory=dict)

class LocationIn(BaseModel):
    latitude: float
    longitude: float
    name: str | None = None

class UpdateIn(BaseModel):
    """Omit a field to leave it alone. An empty ``api_key`` removes the stored key."""

    enabled: bool | None = None
    base_url: str | None = None
    api_key: str | None = None
    location: LocationIn | None = None

class GeocodeOut(BaseModel):
    ok: bool
    error_kind: str | None = None
    message: str = ""
    candidates: list[dict[str, Any]] = Field(default_factory=list)
    source_url: str | None = None

def _row(db: DbSession, ctx: WsCtx, key: str) -> ConnectorOut:
    base = next(r for r in policy.resolve_connectors(ctx.workspace) if r["key"] == key)
    entry = connector_config.get_entry(ctx.workspace, key)
    return ConnectorOut(
        **base,
        base_url=entry.get("base_url"),
        has_api_key=connector_config.has_secret(db, ctx.workspace.id, key),
        location=entry.get("location"),
    )

@router.get("", response_model=list[ConnectorOut])
def list_connectors(db: DbSession, ctx: WsCtx) -> list[ConnectorOut]:
    return [_row(db, ctx, row["key"]) for row in policy.resolve_connectors(ctx.workspace)]

@router.put("/{connector}", response_model=ConnectorOut)
def update_connector(connector: str, payload: UpdateIn, db: DbSession, ctx: WsCtx) -> ConnectorOut:
    """Configure one connector. Owner/admin only: this decides what leaves the building."""
    ctx.require("admin")
    if not is_registered(connector):
        raise NotFound(f"未注册的连接器：{connector}")
    connector_config.save(
        db,
        workspace=ctx.workspace,
        key=connector,
        user_id=ctx.user.id,
        enabled=payload.enabled,
        base_url=payload.base_url,
        api_key=payload.api_key,
        location=payload.location.model_dump() if payload.location else None,
    )
    db.commit()
    return _row(db, ctx, connector)

@router.post("/{connector}/try")
def try_connector(connector: str, payload: TryIn, db: DbSession, ctx: WsCtx) -> dict[str, Any]:
    """Run one guarded fetch. editor+ so a viewer cannot spend outward quota.

    Weather without explicit coordinates falls back to the saved location — the operator's
    own choice, never a guess at which city they meant.
    """
    ctx.require("editor")
    params = dict(payload.params)
    if connector == "weather":
        entry = connector_config.get_entry(ctx.workspace, "weather")
        params = connector_config.weather_params_with_saved_location(entry, params)
    return runner.run(ctx.workspace, connector, params, db=db).as_dict()

@router.post("/smart_trade_workbench/brand-sources")
def workbench_brand_sources(db: DbSession, ctx: WsCtx) -> dict[str, Any]:
    """Read-only preview of Workbench product lines for manual Brand creation.

    The connector guard runs first. This endpoint never writes a Brand, a Brand DNA
    draft or any Workbench mutation; the UI must ask a human before importing values.
    """
    ctx.require("viewer")
    return preview_brand_sources(
        ctx.workspace,
        workspace_id=str(ctx.workspace.id),
        db=db,
    )


@router.get("/geocode/search", response_model=GeocodeOut)
def search_location(q: str, ctx: WsCtx) -> GeocodeOut:
    """City name to coordinates. Keyless, and returns candidates instead of guessing."""
    result = geocode(q)
    return GeocodeOut(
        ok=result.ok,
        error_kind=result.error_kind,
        message=result.message,
        candidates=result.data.get("candidates", []) if result.ok else [],
        source_url=result.source_url,
    )

@router.get("/weather/forecast")
def weather_forecast(ctx: WsCtx, db: DbSession, days: int = MAX_FORECAST_DAYS) -> dict[str, Any]:
    """Daily forecast at the saved location, for planning shoot days.

    Guarded like any connector call: a disabled or killed connector returns ``blocked``
    rather than an empty list, so the calendar can say "unavailable" instead of showing
    a week of blanks that looks like good weather everywhere.
    """
    entry = connector_config.get_entry(ctx.workspace, "weather")
    params = connector_config.weather_params_with_saved_location(entry, {"days": days})
    return runner.run(
        ctx.workspace,
        "weather",
        params,
        db=db,
        adapter=fetch_weather_forecast,
    ).as_dict()
