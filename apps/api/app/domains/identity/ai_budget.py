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
    # Redline 8 three tiers. ``None`` means "no limit at this level"; a call must pass
    # all three, so a generous day cap cannot override a strict per-call cap.
    per_call_max_usd: Decimal | None = None
    per_agent_day_usd: Decimal | None = None
    global_day_usd: Decimal | None = None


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
    tiers: dict[str, Decimal | None] = {}
    for field_name in ("per_call_max_usd", "per_agent_day_usd", "global_day_usd"):
        value = raw.get(field_name)
        if value is None:
            tiers[field_name] = None
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValidationFailed(f"AI 预算 {field_name} 必须是数字")
        try:
            parsed = Decimal(str(value))
        except InvalidOperation as exc:
            raise ValidationFailed(f"AI 预算 {field_name} 不是有效数字") from exc
        if parsed < 0:
            raise ValidationFailed(f"AI 预算 {field_name} 不能为负")
        tiers[field_name] = parsed
    if enabled and max_tokens is None and max_cost_usd is None and not any(tiers.values()):
        raise ValidationFailed("启用 AI 预算时至少配置 max_tokens、max_cost_usd 或某一级日额度")
    return BudgetConfig(
        enabled=enabled,
        period_days=period_days,
        max_tokens=max_tokens,
        max_cost_usd=max_cost_usd,
        **tiers,
    )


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

    tiers_configured = any((budget.per_call_max_usd, budget.per_agent_day_usd, budget.global_day_usd))
    if tiers_configured:
        price = load_prices(s).get(routing.model)
        if price is None:
            details["code"] = "AI_BUDGET_MODEL_UNPRICED"
            return BudgetDecision(
                allowed=False,
                code="AI_BUDGET_MODEL_UNPRICED",
                message=f"日额度已配置，但模型 {routing.model} 未登记精确价格，无法核实本次成本",
                details=details,
            )
        unit = max(price.input_per_million, price.output_per_million)
        reservation_cost = (Decimal(reservation) / Decimal(1_000_000)) * unit
        details["reserved_cost_usd"] = float(reservation_cost)

        if budget.per_call_max_usd is not None and reservation_cost > budget.per_call_max_usd:
            details["code"] = "AI_BUDGET_PER_CALL_LIMIT"
            details["per_call_limit_usd"] = float(budget.per_call_max_usd)
            return BudgetDecision(
                allowed=False,
                code="AI_BUDGET_PER_CALL_LIMIT",
                message=(
                    f"单次调用上限拦截：本次最多占用 ${reservation_cost:.4f}，"
                    f"超过单次上限 ${budget.per_call_max_usd:.4f}"
                ),
                details=details,
            )

        if budget.per_agent_day_usd is not None or budget.global_day_usd is not None:
            today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
            day = summary(db, workspace_id=workspace.id, since=today, group_by="agent")
            agent_today = next((b for b in day["buckets"] if b["key"] == agent_key), None)
            agent_cost = Decimal(str(agent_today["cost_usd"])) if agent_today else Decimal(0)
            day_total = day["total"]["cost_usd"]
            details["agent_cost_today_usd"] = float(agent_cost)
            details["workspace_cost_today_usd"] = float(day_total)

            if budget.per_agent_day_usd is not None and agent_cost + reservation_cost > budget.per_agent_day_usd:
                details["code"] = "AI_BUDGET_AGENT_DAY_LIMIT"
                details["per_agent_day_limit_usd"] = float(budget.per_agent_day_usd)
                return BudgetDecision(
                    allowed=False,
                    code="AI_BUDGET_AGENT_DAY_LIMIT",
                    message=(
                        f"Agent 日额度拦截：{agent_key} 今日已用 ${agent_cost:.4f}，"
                        f"本次最多 ${reservation_cost:.4f}，超过日上限 ${budget.per_agent_day_usd:.4f}"
                    ),
                    details=details,
                )

            if budget.global_day_usd is not None and day_total + reservation_cost > budget.global_day_usd:
                details["code"] = "AI_BUDGET_GLOBAL_DAY_LIMIT"
                details["global_day_limit_usd"] = float(budget.global_day_usd)
                return BudgetDecision(
                    allowed=False,
                    code="AI_BUDGET_GLOBAL_DAY_LIMIT",
                    message=(
                        f"全局日额度拦截：今日已用 ${day_total:.4f}，本次最多 ${reservation_cost:.4f}，"
                        f"超过日上限 ${budget.global_day_usd:.4f}"
                    ),
                    details=details,
                )

    return BudgetDecision(allowed=True, details=details)


def _agent_max_tokens(agent_key: str) -> int:
    from app.ai.agent_registry import AGENTS

    spec = AGENTS.get(agent_key)
    return spec.max_tokens if spec is not None else get_settings().llm_max_tokens
