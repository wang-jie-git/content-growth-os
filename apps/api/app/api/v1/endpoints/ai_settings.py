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
        can_edit=ctx.role in ("owner", "admin"),
    )


@router.get("/workspaces/{workspace_id}/ai-settings/regression-gate", response_model=AgentRegressionGateOut)
def get_regression_gate(db: DbSession, ctx: WsCtx) -> AgentRegressionGateOut:
    config, last_status, baseline_version_id, candidate_version_id = describe_gate(db, ctx.workspace)
    return AgentRegressionGateOut(
        **config.model_dump(),
        can_edit=ctx.role in ("owner", "admin"),
        baseline_version_id=baseline_version_id,
        candidate_version_id=candidate_version_id,
        last_status=last_status,
    )


@router.put("/workspaces/{workspace_id}/ai-settings/regression-gate", response_model=AgentRegressionGateOut)
def put_regression_gate(payload: AgentRegressionGateConfig, db: DbSession, ctx: WsCtx) -> AgentRegressionGateOut:
    if ctx.role not in ("owner", "admin"):
        raise Forbidden("只有 owner/admin 可以修改自动回归拦截策略")
    current = dict(ctx.workspace.settings or {})
    old = resolve_gate(ctx.workspace)
    current["agent_regression_gate"] = payload.model_dump(mode="json")
    ctx.workspace.settings = current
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
    current = dict(ctx.workspace.settings or {})
    old = resolve_budget(ctx.workspace)
    current["ai_budget"] = payload.model_dump()
    ctx.workspace.settings = current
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
        "agent_overrides": {
            key: override.model_dump(exclude_none=True) for key, override in payload.agent_overrides.items()
        },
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


@router.get("/workspaces/{workspace_id}/ai-settings/capabilities")
def capabilities(ctx: WsCtx) -> dict:
    """Honest overlap counts so operators can see the blast radius of a routing change."""
    enabled = sum(1 for a in AGENTS.values() if a.enabled)
    return {"registered_agents": len(AGENTS), "enabled_agents": enabled, "role": ctx.role}
