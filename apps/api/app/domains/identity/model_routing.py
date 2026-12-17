"""Workspace-scoped model routing (blueprint §27.8).

Deployment-level ``Settings`` define which provider connection is available. A workspace
may choose a model per tier and attach a per-request token/timeout ceiling; it cannot
invent a base URL or provider type, and it cannot read or write the deployment API key.

The resolver is shared by task creation (validation) and execution (actual routing), so
what the settings API reports is what ``TaskRunner`` uses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings, get_settings
from app.core.errors import ValidationFailed
from app.domains.identity.models import Workspace

MODEL_TIERS = ("default", "fast")
_SETTINGS_KEY = "ai_routing"
_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/+@-]{0,119}$")
_PROVIDER_MODES = {"deployment", "mock"}


def deployment_provider_mode(settings: Settings) -> str:
    """Actual provider type, independent of the workspace-chosen execution mode."""
    return "mock" if settings.llm_provider == "mock" else "deployment"


def provider_for_routing(mode: str, settings: Settings | None = None) -> str:
    """``mock`` is an explicit opt-in for local/demo environments only."""
    return "mock" if mode == "mock" else (settings or get_settings()).llm_provider


def default_routing(settings: Settings | None = None) -> dict[str, Any]:
    """What a workspace uses when it has never configured routing. Explicit, never guessed."""
    s = settings or get_settings()
    return {
        "models": {"default": s.llm_default_model, "fast": s.llm_fast_model},
        "max_tokens": None,
        "timeout_seconds": None,
        "provider_mode": "deployment",
    }


@dataclass(frozen=True)
class AgentRouting:
    tier: str
    model: str
    max_tokens: int
    timeout_seconds: float
    provider_mode: str
    source: str
    agent_key: str


@dataclass(frozen=True)
class EffectiveRouting:
    models: dict[str, str]
    max_tokens: int
    timeout_seconds: float
    provider_mode: str
    agent_overrides: dict[str, dict[str, Any]] | None = None

    def for_agent(self, agent_key: str, requested_tier: str | None = None) -> AgentRouting:
        """Resolve one run. An explicit task tier wins; otherwise use this Agent's tier.

        Agent overrides may only select a documented tier and tighten the token/timeout
        ceiling. They cannot change provider, credentials, or raise a deployment cap.
        """
        override = (self.agent_overrides or {}).get(agent_key, {})
        explicit = requested_tier is not None and requested_tier != ""
        tier = str(requested_tier) if explicit else str(override.get("tier") or "default")
        if tier not in MODEL_TIERS:
            raise ValidationFailed(f"未知的模型层级：{tier}")
        max_tokens = self.max_tokens
        timeout_seconds = self.timeout_seconds
        if not explicit and override.get("max_tokens") is not None:
            max_tokens = min(max_tokens, int(override["max_tokens"]))
        if not explicit and override.get("timeout_seconds") is not None:
            timeout_seconds = min(timeout_seconds, float(override["timeout_seconds"]))
        return AgentRouting(
            tier=tier,
            model=self.models[tier],
            max_tokens=max_tokens,
            timeout_seconds=timeout_seconds,
            provider_mode=self.provider_mode,
            source="task" if explicit else ("agent" if override else "default"),
            agent_key=agent_key,
        )


def resolve_routing(workspace: Workspace | None, settings: Settings | None = None) -> EffectiveRouting:
    s = settings or get_settings()
    if workspace is not None:
        # Redline 13: an unknown settings version must not be read as the current shape.
        from app.domains.identity.workspace_settings import assert_supported

        assert_supported(workspace.settings)
    default = default_routing(s)
    raw = (workspace.settings or {}).get(_SETTINGS_KEY) if workspace is not None else None
    if not isinstance(raw, dict):
        raw = {}
    # A workspace that has not opted into mock follows whatever the deployment runs,
    # including a mock deployment used by tests. Mock is only "explicit" once saved.

    raw_models = raw.get("models")
    models: dict[str, str] = {}
    for tier in MODEL_TIERS:
        candidate = raw_models.get(tier) if isinstance(raw_models, dict) else None
        if candidate is None:
            models[tier] = default["models"][tier]
        elif isinstance(candidate, str) and _MODEL_RE.fullmatch(candidate):
            models[tier] = candidate
        else:
            # Stored JSON is not schema-validated by Postgres. A bad value must fail loudly
            # rather than silently falling through to a model the operator did not choose.
            raise ValidationFailed(f"工作区模型路由中的 {tier} 模型名无效")

    max_tokens = _clamp_int(raw.get("max_tokens"), 256, s.llm_max_tokens, default=s.llm_max_tokens, field="max_tokens")
    timeout_seconds = _clamp_number(
        raw.get("timeout_seconds"), 5.0, s.llm_request_timeout_seconds, default=s.llm_request_timeout_seconds,
        field="timeout_seconds",
    )
    provider_mode = raw.get("provider_mode", "deployment")
    if provider_mode not in _PROVIDER_MODES:
        raise ValidationFailed("工作区模型路由的 provider_mode 无效")
    if provider_mode == "mock" and s.app_env == "prod":
        raise ValidationFailed("生产环境不允许工作区切换到 mock provider（回放/桩输出会冒充真实生成）")
    agent_overrides = _parse_agent_overrides(raw.get("agent_overrides"), max_tokens, timeout_seconds)
    return EffectiveRouting(
        models=models,
        max_tokens=max_tokens,
        timeout_seconds=timeout_seconds,
        provider_mode=provider_mode,
        agent_overrides=agent_overrides,
    )


def _parse_agent_overrides(raw: Any, max_tokens: int, timeout_seconds: float) -> dict[str, dict[str, Any]]:
    """Read historical JSONB defensively: unknown Agents and provider fields fail loudly."""
    from app.ai.agent_registry import AGENTS

    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValidationFailed("Agent 模型覆盖必须是对象")
    out: dict[str, dict[str, Any]] = {}
    for agent_key, value in raw.items():
        if agent_key not in AGENTS:
            raise ValidationFailed(f"Agent 模型覆盖引用了未注册的 Agent：{agent_key}")
        if not isinstance(value, dict):
            raise ValidationFailed(f"Agent {agent_key} 的模型覆盖必须是对象")
        unknown = set(value) - {"tier", "max_tokens", "timeout_seconds"}
        if unknown:
            raise ValidationFailed(f"Agent {agent_key} 的模型覆盖包含未知字段：{', '.join(sorted(unknown))}")
        tier = value.get("tier")
        if tier not in MODEL_TIERS:
            raise ValidationFailed(f"Agent {agent_key} 的模型层级无效")
        entry: dict[str, Any] = {"tier": tier}
        if value.get("max_tokens") is not None:
            entry["max_tokens"] = _clamp_int(
                value["max_tokens"], 256, max_tokens, default=max_tokens, field=f"{agent_key}.max_tokens"
            )
        if value.get("timeout_seconds") is not None:
            entry["timeout_seconds"] = _clamp_number(
                value["timeout_seconds"], 5.0, timeout_seconds, default=timeout_seconds,
                field=f"{agent_key}.timeout_seconds",
            )
        out[agent_key] = entry
    return out


def _clamp_int(value: Any, minimum: int, maximum: int, *, default: int, field: str) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationFailed(f"{field} 必须是整数")
    if not minimum <= value <= maximum:
        raise ValidationFailed(f"{field} 必须在 {minimum} 到 {maximum} 之间")
    return value


def _clamp_number(value: Any, minimum: float, maximum: float, *, default: float, field: str) -> float:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationFailed(f"{field} 必须是数字")
    if not minimum <= float(value) <= maximum:
        raise ValidationFailed(f"{field} 必须在 {minimum:g} 到 {maximum:g} 之间")
    return float(value)
