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
class EffectiveRouting:
    models: dict[str, str]
    max_tokens: int
    timeout_seconds: float
    provider_mode: str


def resolve_routing(workspace: Workspace | None, settings: Settings | None = None) -> EffectiveRouting:
    s = settings or get_settings()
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
    return EffectiveRouting(
        models=models,
        max_tokens=max_tokens,
        timeout_seconds=timeout_seconds,
        provider_mode=provider_mode,
    )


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
