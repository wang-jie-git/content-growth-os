"""API schemas for workspace-scoped AI model routing."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MODEL_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:/+@-]{0,119}$"


class RoutingModelTiers(BaseModel):
    default: str | None = Field(default=None, min_length=1, max_length=120, pattern=MODEL_PATTERN)
    fast: str | None = Field(default=None, min_length=1, max_length=120, pattern=MODEL_PATTERN)


class AgentRoutingOverride(BaseModel):
    """Agent-specific knobs. Provider and credentials intentionally have no place here."""

    model_config = ConfigDict(extra="forbid")

    tier: str
    max_tokens: int | None = Field(default=None, ge=256)
    timeout_seconds: float | None = Field(default=None, ge=5)

    @field_validator("tier")
    @classmethod
    def _known_tier(cls, value: str) -> str:
        if value not in ("default", "fast"):
            raise ValueError("Agent 模型层级必须是 default 或 fast")
        return value


class AgentRoutingOut(BaseModel):
    tier: str
    model: str
    source: str
    max_tokens: int
    timeout_seconds: float


class AiRoutingConfig(BaseModel):
    """Editable workspace fields. ``None`` means "follow deployment", not empty string.

    ``model_config.provider_mode`` is accepted so the API can be exercised as the same
    shape the UI edits. Only ``deployment`` can actually execute; ``mock`` is guarded by
    the runtime (test environments only) and the service rejects it in production.
    """

    models: RoutingModelTiers
    max_tokens: int | None = Field(default=None, ge=256)
    timeout_seconds: float | None = Field(default=None, ge=5)
    provider_mode: str = "deployment"
    agent_overrides: dict[str, AgentRoutingOverride] = Field(default_factory=dict)

    @field_validator("models")
    @classmethod
    def _non_empty_models(cls, value: RoutingModelTiers) -> RoutingModelTiers:
        if value.default is None and value.fast is None:
            raise ValueError("至少配置一个模型层级")
        return value

    @model_validator(mode="after")
    def _provider_mode(self) -> AiRoutingConfig:
        if self.provider_mode not in ("deployment", "mock"):
            raise ValueError("provider_mode 必须是 deployment 或 mock")
        return self


class AiBudgetConfig(BaseModel):
    enabled: bool = False
    period_days: int = Field(default=30, ge=1, le=365)
    max_tokens: int | None = Field(default=None, ge=1)
    max_cost_usd: float | None = Field(default=None, ge=0)
    # Redline 8: three tiers, checked independently. None means "no limit here".
    per_call_max_usd: float | None = Field(default=None, ge=0)
    per_agent_day_usd: float | None = Field(default=None, ge=0)
    global_day_usd: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _has_a_limit(self) -> AiBudgetConfig:
        tiers = (self.per_call_max_usd, self.per_agent_day_usd, self.global_day_usd)
        if self.enabled and self.max_tokens is None and self.max_cost_usd is None and not any(tiers):
            raise ValueError("启用预算时至少配置 max_tokens、max_cost_usd 或某一级日额度")
        return self


class AiBudgetOut(BaseModel):
    enabled: bool
    period_days: int
    max_tokens: int | None
    max_cost_usd: float | None
    per_call_max_usd: float | None = None
    per_agent_day_usd: float | None = None
    global_day_usd: float | None = None
    can_edit: bool


class ProviderConnectionOut(BaseModel):
    provider: str
    base_url: str
    has_api_key: bool
    deployment_mode: str


class AiRoutingOut(BaseModel):
    """Includes the deployment ceiling so the UI can explain why a field is bounded."""

    models: dict[str, str]
    inherited_models: dict[str, str]
    max_tokens: int
    timeout_seconds: float
    provider_mode: str
    provider: ProviderConnectionOut
    limits: dict[str, float | int]
    agent_overrides: dict[str, AgentRoutingOverride]
    agent_routing: dict[str, AgentRoutingOut]
    can_edit: bool


class AgentRegressionGateConfig(BaseModel):
    """Conservative enable gate for Skill bindings; no deployment or rollback authority."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    agent_key: str | None = Field(default=None, min_length=1, max_length=64)
    baseline_evaluation_id: uuid.UUID | None = None
    candidate_evaluation_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _valid_when_enabled(self) -> AgentRegressionGateConfig:
        if self.enabled and (self.baseline_evaluation_id is None or self.candidate_evaluation_id is None):
            raise ValueError("启用自动回归拦截时必须配置基线与对照评测")
        if (
            self.baseline_evaluation_id is not None
            and self.candidate_evaluation_id is not None
            and self.baseline_evaluation_id == self.candidate_evaluation_id
        ):
            raise ValueError("基线与对照评测必须不同")
        return self


class AgentRegressionGateOut(AgentRegressionGateConfig):
    can_edit: bool
    baseline_version_id: uuid.UUID | None = None
    candidate_version_id: uuid.UUID | None = None
    last_status: str | None = None
    last_reason: str | None = None
