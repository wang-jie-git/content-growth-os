"""Workspace AI budget gates.

A budget is a conservative execution guard, not billing. It reads real usage rows,
reserves the full ceiling of the next call, and refuses to guess a cost when the exact
model has no configured price. The workspace config lives in ``workspaces.settings``
and is validated on read because JSONB has no schema of its own.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import ValidationFailed
from app.domains.identity.model_routing import resolve_routing
from app.domains.identity.models import Workspace

_SETTINGS_KEY = "ai_budget"


@dataclass(frozen=True)
class BudgetConfig:
    enabled: bool
    period_days: int
    max_tokens: int | None
    max_cost_usd: Decimal | None


@dataclass(frozen=True)
class BudgetDecision:
    allowed: bool
    code: str = ""
    message: str = ""
    details: dict[str, Any] | None = None


def default_budget() -> BudgetConfig:
    return BudgetConfig(enabled=False, period_days=30, max_tokens=None, max_cost_usd=None)


def resolve_budget(workspace: Workspace | None) -> BudgetConfig:
    if workspace is not None:
        from app.domains.identity.workspace_settings import assert_supported

        assert_supported(workspace.settings)
    raw = (workspace.settings or {}).get(_SETTINGS_KEY) if workspace is not None else None
    if raw is None:
        return default_budget()
    if not isinstance(raw, dict):
        raise ValidationFailed("AI 预算配置必须是对象")
    enabled = raw.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ValidationFailed("AI 预算 enabled 必须是布尔值")
    period_days = raw.get("period_days", 30)
    if isinstance(period_days, bool) or not isinstance(period_days, int) or not 1 <= period_days <= 365:
        raise ValidationFailed("AI 预算 period_days 必须在 1 到 365 之间")
    max_tokens = raw.get("max_tokens")
    if max_tokens is not None:
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
            raise ValidationFailed("AI 预算 max_tokens 必须是正整数")
    max_cost_usd = raw.get("max_cost_usd")
    if max_cost_usd is not None:
        if isinstance(max_cost_usd, bool) or not isinstance(max_cost_usd, (int, float, str)):
            raise ValidationFailed("AI 预算 max_cost_usd 必须是数字")
        try:
            max_cost_usd = Decimal(str(max_cost_usd))
        except InvalidOperation as exc:
            raise ValidationFailed("AI 预算 max_cost_usd 不是有效数字") from exc
        if max_cost_usd < 0:
            raise ValidationFailed("AI 预算 max_cost_usd 不能为负")
    if enabled and max_tokens is None and max_cost_usd is None:
        raise ValidationFailed("启用 AI 预算时至少配置 max_tokens 或 max_cost_usd")
    return BudgetConfig(enabled=enabled, period_days=period_days, max_tokens=max_tokens, max_cost_usd=max_cost_usd)


def evaluate(
    db: Session,
    workspace: Workspace,
    *,
    agent_key: str,
    requested_tier: str | None = None,
    settings: Settings | None = None,
) -> BudgetDecision:
    """Decide whether the next provider call is allowed under the workspace budget."""
    budget = resolve_budget(workspace)
    if not budget.enabled:
        return BudgetDecision(allowed=True)

    s = settings or get_settings()
    routing = resolve_routing(workspace, s).for_agent(agent_key, requested_tier)
    reservation = min(routing.max_tokens, _agent_max_tokens(agent_key))
    since = datetime.now(UTC) - timedelta(days=budget.period_days)

    from app.domains.ai_runtime.usage import load_prices
    from app.domains.ai_runtime.usage_service import summary

    current = summary(db, workspace_id=workspace.id, since=since, group_by="model")
    total = current["total"]
    details: dict[str, Any] = {
        "period_days": budget.period_days,
        "used_tokens": total["total_tokens"],
        "reserved_tokens": reservation,
        "used_cost_usd": float(total["cost_usd"]),
        "cost_complete": current["cost_complete"],
    }

    if budget.max_tokens is not None:
        projected = total["total_tokens"] + reservation
        details["token_limit"] = budget.max_tokens
        details["projected_tokens"] = projected
        if projected > budget.max_tokens:
            details["code"] = "AI_BUDGET_TOKEN_LIMIT"
            return BudgetDecision(
                allowed=False,
                code="AI_BUDGET_TOKEN_LIMIT",
                message=(
                    f"AI 预算拦截：近 {budget.period_days} 天已用 {total['total_tokens']} tokens，"
                    f"本次预计占用 {reservation}，超过上限 {budget.max_tokens}"
                ),
                details=details,
            )

    if budget.max_cost_usd is not None:
        details["cost_limit_usd"] = float(budget.max_cost_usd)
        price = load_prices(s).get(routing.model)
        if price is None:
            details["code"] = "AI_BUDGET_MODEL_UNPRICED"
            return BudgetDecision(
                allowed=False,
                code="AI_BUDGET_MODEL_UNPRICED",
                message=f"AI 成本预算已启用，但模型 {routing.model} 未登记精确价格，无法核实本次成本",
                details=details,
            )
        if not current["cost_complete"] and total["calls"] > 0:
            details["code"] = "AI_BUDGET_COST_UNVERIFIABLE"
            return BudgetDecision(
                allowed=False,
                code="AI_BUDGET_COST_UNVERIFIABLE",
                message=f"近 {budget.period_days} 天有 {total['unpriced_calls']} 次调用未计价，成本预算无法核实",
                details=details,
            )
        unit = max(price.input_per_million, price.output_per_million)
        projected_cost = total["cost_usd"] + (Decimal(reservation) / Decimal(1_000_000)) * unit
        details["projected_cost_usd"] = float(projected_cost)
        if projected_cost > budget.max_cost_usd:
            details["code"] = "AI_BUDGET_COST_LIMIT"
            return BudgetDecision(
                allowed=False,
                code="AI_BUDGET_COST_LIMIT",
                message=(
                    f"AI 预算拦截：近 {budget.period_days} 天估算成本 ${total['cost_usd']:.4f}，"
                    f"本次预计最多 ${(projected_cost - total['cost_usd']):.4f}，超过上限 ${budget.max_cost_usd:.4f}"
                ),
                details=details,
            )

    return BudgetDecision(allowed=True, details=details)


def _agent_max_tokens(agent_key: str) -> int:
    from app.ai.agent_registry import AGENTS

    spec = AGENTS.get(agent_key)
    return spec.max_tokens if spec is not None else get_settings().llm_max_tokens
