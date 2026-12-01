"""API schemas for workspace-scoped AI model routing."""

from __future__ import annotations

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
