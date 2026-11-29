"""Base output contract shared by every agent (blueprint §10).

Each agent schema extends ``AgentOutput`` so the runtime can always surface
assumptions, missing information and warnings regardless of agent.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AgentOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    summary: str = Field(description="给用户看的一段简洁结果摘要，不包含思维链。")
    assumptions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class SourceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    url: str | None = None
    published_at: str | None = None
    note: str | None = None


class AgentErrorReport(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


RiskLevel = Literal["low", "medium", "high"]


def to_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Provider-facing JSON schema (strict mode compatible)."""
    schema = model.model_json_schema()
    schema.setdefault("additionalProperties", False)
    return schema


def validate_output(model: type[BaseModel], payload: dict[str, Any]) -> BaseModel:
    """Pydantic is the boundary validator; raises pydantic.ValidationError."""
    return model.model_validate(payload)
