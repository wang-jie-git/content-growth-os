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
from app.core.errors import Forbidden, NotFound, ValidationFailed
from app.domains import audit
from app.domains.identity import workspace_settings
from app.domains.identity.agent_regression_gate import describe_gate, resolve_gate
from app.domains.identity.ai_budget import resolve_budget
from app.domains.identity.model_routing import (
    MODEL_TIERS,
    default_routing,
    deployment_provider_mode,
    resolve_routing,
)
from app.domains.identity.model_routing_schemas import (
    AgentRegressionGateConfig,
    AgentRegressionGateOut,
    AgentRoutingOut,
    AiBudgetConfig,
    AiBudgetOut,
    AiRoutingConfig,
    AiRoutingOut,
    ProviderConnectionOut,
)
from app.domains.identity.workspace_provider import (
    decrypt_api_key,
    encrypt_api_key,
    get_connection,
    remove_connection,
    save_connection,
    validate_base_url,
)
from app.domains.identity.workspace_provider_schemas import (
    WorkspaceProviderConnectionIn,
    WorkspaceProviderConnectionOut,
)

router = APIRouter(tags=["ai"])


def _routing_out(workspace, can_edit: bool) -> AiRoutingOut:
    s = get_settings()
    effective = resolve_routing(workspace, s)
    inherited = default_routing(s)["models"]
    mode = deployment_provider_mode(s)
    agent_routing = {
        key: AgentRoutingOut(
            tier=agent.tier,
            model=agent.model,
            source=agent.source,
            max_tokens=agent.max_tokens,
            timeout_seconds=agent.timeout_seconds,
        )
        for key in AGENTS
        for agent in (effective.for_agent(key),)
    }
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
        agent_overrides=effective.agent_overrides or {},
        agent_routing=agent_routing,
        can_edit=can_edit,
    )


@router.get("/workspaces/{workspace_id}/ai-settings/routing", response_model=AiRoutingOut)
def get_routing(ctx: WsCtx) -> AiRoutingOut:
    return _routing_out(ctx.workspace, ctx.role in ("owner", "admin"))


@router.get("/workspaces/{workspace_id}/ai-settings/budget", response_model=AiBudgetOut)
def get_budget(ctx: WsCtx) -> AiBudgetOut:
    budget = resolve_budget(ctx.workspace)
    return AiBudgetOut(
        enabled=budget.enabled,
        period_days=budget.period_days,
        max_tokens=budget.max_tokens,
        max_cost_usd=float(budget.max_cost_usd) if budget.max_cost_usd is not None else None,
        per_call_max_usd=float(budget.per_call_max_usd) if budget.per_call_max_usd is not None else None,
        per_agent_day_usd=float(budget.per_agent_day_usd) if budget.per_agent_day_usd is not None else None,
        global_day_usd=float(budget.global_day_usd) if budget.global_day_usd is not None else None,
        can_edit=ctx.role in ("owner", "admin"),
    )


@router.get("/workspaces/{workspace_id}/ai-settings/regression-gate", response_model=AgentRegressionGateOut)
def get_regression_gate(db: DbSession, ctx: WsCtx) -> AgentRegressionGateOut:
    config, last_status, last_reason, baseline_version_id, candidate_version_id = describe_gate(
        db, ctx.workspace
    )
    return AgentRegressionGateOut(
        **config.model_dump(),
        can_edit=ctx.role in ("owner", "admin"),
        baseline_version_id=baseline_version_id,
        candidate_version_id=candidate_version_id,
        last_status=last_status,
        last_reason=last_reason,
    )


@router.put("/workspaces/{workspace_id}/ai-settings/regression-gate", response_model=AgentRegressionGateOut)
def put_regression_gate(payload: AgentRegressionGateConfig, db: DbSession, ctx: WsCtx) -> AgentRegressionGateOut:
    if ctx.role not in ("owner", "admin"):
        raise Forbidden("只有 owner/admin 可以修改自动回归拦截策略")
    old = resolve_gate(ctx.workspace)
    workspace_settings.write_key(ctx.workspace, "agent_regression_gate", payload.model_dump(mode="json"))
    audit.record(
        db,
        workspace_id=ctx.workspace.id,
        action="workspace.agent_regression_gate.updated",
        entity_type="workspace",
        entity_id=ctx.workspace.id,
        actor_user_id=ctx.user.id,
        metadata={"from": old.model_dump(mode="json"), "to": payload.model_dump(mode="json")},
    )
    db.commit()
    db.refresh(ctx.workspace)
    return get_regression_gate(db, ctx)


@router.put("/workspaces/{workspace_id}/ai-settings/budget", response_model=AiBudgetOut)
def put_budget(payload: AiBudgetConfig, db: DbSession, ctx: WsCtx) -> AiBudgetOut:
    if ctx.role not in ("owner", "admin"):
        raise Forbidden("只有 owner/admin 可以修改 AI 预算")
    old = resolve_budget(ctx.workspace)
    workspace_settings.write_key(ctx.workspace, "ai_budget", payload.model_dump())
    audit.record(
        db,
        workspace_id=ctx.workspace.id,
        action="workspace.ai_budget.updated",
        entity_type="workspace",
        entity_id=ctx.workspace.id,
        actor_user_id=ctx.user.id,
        metadata={"from": old.__dict__, "to": payload.model_dump()},
    )
    db.commit()
    db.refresh(ctx.workspace)
    return get_budget(ctx)


@router.put("/workspaces/{workspace_id}/ai-settings/routing", response_model=AiRoutingOut)
def put_routing(payload: AiRoutingConfig, db: DbSession, ctx: WsCtx) -> AiRoutingOut:
    if ctx.role not in ("owner", "admin"):
        raise Forbidden("只有 owner/admin 可以修改模型路由")
    s = get_settings()
    unknown_agents = sorted(set(payload.agent_overrides) - set(AGENTS))
    if unknown_agents:
        raise NotFound(f"未注册的 Agent：{', '.join(unknown_agents)}")
    # Validate against deployment caps before persisting, so an impossible request is
    # rejected even though Workspace.settings is plain JSONB.
    if payload.max_tokens is not None and payload.max_tokens > s.llm_max_tokens:
        raise ValidationFailed(f"max_tokens 不能超过部署上限 {s.llm_max_tokens}")
    if payload.timeout_seconds is not None and payload.timeout_seconds > s.llm_request_timeout_seconds:
        raise ValidationFailed(f"timeout_seconds 不能超过部署上限 {s.llm_request_timeout_seconds:g}")
    if payload.provider_mode == "mock" and s.app_env == "prod":
        raise ValidationFailed("生产环境不允许工作区切换到 mock provider")
    old_overrides = resolve_routing(ctx.workspace, s).agent_overrides or {}
    for key, override in payload.agent_overrides.items():
        if override.max_tokens is not None and override.max_tokens > (payload.max_tokens or s.llm_max_tokens):
            raise ValidationFailed(f"Agent {key} 的 max_tokens 不能超过工作区上限")
        if override.timeout_seconds is not None and override.timeout_seconds > (
            payload.timeout_seconds or s.llm_request_timeout_seconds
        ):
            raise ValidationFailed(f"Agent {key} 的 timeout_seconds 不能超过工作区超时")

    old = resolve_routing(ctx.workspace, s)
    old_models = dict(old.models)
    models = {
        "default": payload.models.default or default_routing(s)["models"]["default"],
        "fast": payload.models.fast or default_routing(s)["models"]["fast"],
    }
    workspace_settings.write_key(
        ctx.workspace,
        "ai_routing",
        {
            "models": models,
            "max_tokens": payload.max_tokens,
            "timeout_seconds": payload.timeout_seconds,
            "provider_mode": payload.provider_mode,
            "agent_overrides": {
                key: override.model_dump(exclude_none=True) for key, override in payload.agent_overrides.items()
            },
        },
    )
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
            "agent_overrides": {
                "from": old_overrides,
                "to": {key: override.model_dump(exclude_none=True) for key, override in payload.agent_overrides.items()},
            },
        },
    )
    db.commit()
    clear_provider_cache()
    db.refresh(ctx.workspace)
    return _routing_out(ctx.workspace, True)


@router.get(
    "/workspaces/{workspace_id}/ai-settings/provider-connection",
    response_model=WorkspaceProviderConnectionOut,
)
def get_provider_connection(db: DbSession, ctx: WsCtx) -> WorkspaceProviderConnectionOut:
    s = get_settings()
    row = get_connection(db, ctx.workspace.id)
    if row is None:
        return WorkspaceProviderConnectionOut(
            provider="openai_compatible",
            base_url=s.llm_base_url,
            has_api_key=bool(s.llm_api_key),
            default_model=s.llm_default_model,
            fast_model=s.llm_fast_model,
            enabled=False,
            source="deployment",
            can_edit=ctx.role in ("owner", "admin"),
        )
    return WorkspaceProviderConnectionOut(
        provider=row.provider,
        base_url=row.base_url,
        has_api_key=bool(row.encrypted_api_key),
        default_model=row.default_model,
        fast_model=row.fast_model,
        enabled=row.enabled,
        source="workspace",
        can_edit=ctx.role in ("owner", "admin"),
    )


@router.put(
    "/workspaces/{workspace_id}/ai-settings/provider-connection",
    response_model=WorkspaceProviderConnectionOut,
)
def put_provider_connection(
    payload: WorkspaceProviderConnectionIn, db: DbSession, ctx: WsCtx
) -> WorkspaceProviderConnectionOut:
    if ctx.role not in ("owner", "admin"):
        raise Forbidden("只有 owner/admin 可以修改工作区 Provider 连接")
    s = get_settings()
    validate_base_url(payload.base_url, s)
    if payload.api_key.strip():
        # Verify early that saved credentials can be decrypted later, before changing DB state.
        decrypt_api_key(encrypt_api_key(payload.api_key.strip(), s), s)
    previous = get_connection(db, ctx.workspace.id)
    before = {
        "source": "workspace" if previous else "deployment",
        "has_api_key": bool(previous.encrypted_api_key) if previous else bool(s.llm_api_key),
        "base_url": previous.base_url if previous else s.llm_base_url,
        "enabled": previous.enabled if previous else False,
    }
    row = save_connection(
        db,
        workspace_id=ctx.workspace.id,
        actor_id=ctx.user.id,
        payload=payload,
        settings=s,
    )
    after = {
        "source": "workspace",
        "has_api_key": True,
        "base_url": row.base_url,
        "enabled": row.enabled,
        "default_model": row.default_model,
        "fast_model": row.fast_model,
    }
    audit.record(
        db,
        workspace_id=ctx.workspace.id,
        action="workspace.provider_connection.updated",
        entity_type="workspace",
        entity_id=ctx.workspace.id,
        actor_user_id=ctx.user.id,
        metadata={"from": before, "to": after},
    )
    db.commit()
    clear_provider_cache()
    db.refresh(row)
    return get_provider_connection(db, ctx)


@router.delete(
    "/workspaces/{workspace_id}/ai-settings/provider-connection",
    response_model=WorkspaceProviderConnectionOut,
)
def delete_provider_connection(db: DbSession, ctx: WsCtx) -> WorkspaceProviderConnectionOut:
    if ctx.role not in ("owner", "admin"):
        raise Forbidden("只有 owner/admin 可以删除工作区 Provider 连接")
    previous = get_connection(db, ctx.workspace.id)
    if previous is not None:
        audit.record(
            db,
            workspace_id=ctx.workspace.id,
            action="workspace.provider_connection.deleted",
            entity_type="workspace",
            entity_id=ctx.workspace.id,
            actor_user_id=ctx.user.id,
            metadata={
                "from": {
                    "source": "workspace",
                    "has_api_key": bool(previous.encrypted_api_key),
                    "base_url": previous.base_url,
                    "enabled": previous.enabled,
                }
            },
        )
    remove_connection(db, ctx.workspace.id)
    db.commit()
    clear_provider_cache()
    return get_provider_connection(db, ctx)


@router.get("/workspaces/{workspace_id}/ai-settings/capabilities")
def capabilities(ctx: WsCtx) -> dict:
    """Honest overlap counts so operators can see the blast radius of a routing change."""
    enabled = sum(1 for a in AGENTS.values() if a.enabled)
    return {"registered_agents": len(AGENTS), "enabled_agents": enabled, "role": ctx.role}
