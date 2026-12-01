"""Workspace AI settings: model routing, execution ceiling and provider capability.

Secrets never cross this boundary. The response exposes only whether a deployment key
exists, never its value or a masked fragment.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.ai.agent_registry import AGENTS
from app.ai.providers.registry import clear_provider_cache
from app.core.config import get_settings
from app.core.dependencies import DbSession, WsCtx
from app.core.errors import Forbidden, ValidationFailed
from app.domains import audit
from app.domains.identity.model_routing import (
    MODEL_TIERS,
    default_routing,
    deployment_provider_mode,
    resolve_routing,
)
from app.domains.identity.model_routing_schemas import (
    AiRoutingConfig,
    AiRoutingOut,
    ProviderConnectionOut,
)

router = APIRouter(tags=["ai"])


def _routing_out(workspace, can_edit: bool) -> AiRoutingOut:
    s = get_settings()
    effective = resolve_routing(workspace, s)
    inherited = default_routing(s)["models"]
    mode = deployment_provider_mode(s)
    return AiRoutingOut(
        models=effective.models,
        inherited_models={tier: inherited[tier] for tier in MODEL_TIERS},
        max_tokens=effective.max_tokens,
        timeout_seconds=effective.timeout_seconds,
        provider_mode=effective.provider_mode,
        provider=ProviderConnectionOut(
            provider=s.llm_provider,
            base_url=s.llm_base_url,
            has_api_key=bool(s.llm_api_key),
            deployment_mode=mode,
        ),
        limits={
            "max_tokens": s.llm_max_tokens,
            "timeout_seconds": s.llm_request_timeout_seconds,
        },
        can_edit=can_edit,
    )


@router.get("/workspaces/{workspace_id}/ai-settings/routing", response_model=AiRoutingOut)
def get_routing(ctx: WsCtx) -> AiRoutingOut:
    return _routing_out(ctx.workspace, ctx.role in ("owner", "admin"))


@router.put("/workspaces/{workspace_id}/ai-settings/routing", response_model=AiRoutingOut)
def put_routing(payload: AiRoutingConfig, db: DbSession, ctx: WsCtx) -> AiRoutingOut:
    if ctx.role not in ("owner", "admin"):
        raise Forbidden("只有 owner/admin 可以修改模型路由")
    s = get_settings()
    # Validate against deployment caps before persisting, so an impossible request is
    # rejected even though Workspace.settings is plain JSONB.
    if payload.max_tokens is not None and payload.max_tokens > s.llm_max_tokens:
        raise ValidationFailed(f"max_tokens 不能超过部署上限 {s.llm_max_tokens}")
    if payload.timeout_seconds is not None and payload.timeout_seconds > s.llm_request_timeout_seconds:
        raise ValidationFailed(f"timeout_seconds 不能超过部署上限 {s.llm_request_timeout_seconds:g}")
    if payload.provider_mode == "mock" and s.app_env == "prod":
        raise ValidationFailed("生产环境不允许工作区切换到 mock provider")

    current = dict(ctx.workspace.settings or {})
    old = resolve_routing(ctx.workspace, s)
    old_models = dict(old.models)
    models = {
        "default": payload.models.default or default_routing(s)["models"]["default"],
        "fast": payload.models.fast or default_routing(s)["models"]["fast"],
    }
    current["ai_routing"] = {
        "models": models,
        "max_tokens": payload.max_tokens,
        "timeout_seconds": payload.timeout_seconds,
        "provider_mode": payload.provider_mode,
    }
    ctx.workspace.settings = current
    audit.record(
        db,
        workspace_id=ctx.workspace.id,
        action="workspace.ai_routing.updated",
        entity_type="workspace",
        entity_id=ctx.workspace.id,
        actor_user_id=ctx.user.id,
        metadata={
            "models": {"from": old_models, "to": models},
            "max_tokens": payload.max_tokens,
            "timeout_seconds": payload.timeout_seconds,
            "provider_mode": {"from": old.provider_mode, "to": payload.provider_mode},
        },
    )
    db.commit()
    clear_provider_cache()
    db.refresh(ctx.workspace)
    return _routing_out(ctx.workspace, True)


@router.get("/workspaces/{workspace_id}/ai-settings/capabilities")
def capabilities(ctx: WsCtx) -> dict:
    """Honest overlap counts so operators can see the blast radius of a routing change."""
    enabled = sum(1 for a in AGENTS.values() if a.enabled)
    return {"registered_agents": len(AGENTS), "enabled_agents": enabled, "role": ctx.role}
