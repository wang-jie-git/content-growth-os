"""Base output contract shared by every agent (blueprint §10).

Each agent schema extends ``AgentOutput`` so the runtime can always surface
assumptions, missing information and warnings regardless of agent.
"""

from __future__ import annotations

from typing import Any, Literal, get_origin

from pydantic import BaseModel, ConfigDict, Field
from pydantic_core import PydanticUndefined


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
    """Provider-facing JSON schema.

    Normal ``model_json_schema()`` leaves defaulted fields out of ``required``.
    OpenAI-compatible ``json_schema`` strict mode demands every property be required,
    and some providers (observed on Agnes) then fill omitted properties with ``null``,
    which pydantic turns back into the field default -> a silent, plausible-looking
    empty value. We therefore require every property and allow null explicitly.
    """
    schema = model.model_json_schema()
    schema.setdefault("additionalProperties", False)
    properties: dict[str, Any] = schema.get("properties", {})
    for spec in properties.values():
        _allow_null(spec)
    schema["required"] = list(properties)
    return schema


def _allow_null(spec: dict[str, Any]) -> None:
    if "type" in spec and isinstance(spec["type"], str):
        if spec["type"] != "null":
            spec["type"] = [spec["type"], "null"]
    elif "anyOf" in spec:
        if not any(o.get("type") == "null" for o in spec["anyOf"]):
            spec["anyOf"].append({"type": "null"})
    spec.pop("default", None)


def normalize_nulls(model: type[BaseModel], payload: dict[str, Any]) -> dict[str, Any]:
    """Coerce explicit ``null`` from the provider into the field's default / empty value.

    The provider is forced to emit every field (strict mode) and may legitimately say
    "no evidence" with ``null``. That must map to an empty value of the *declared*
    type, not to a validation error and not to a made-up string.
    """
    fields = model.model_fields
    out: dict[str, Any] = {}
    for key, value in payload.items():
        field = fields.get(key)
        if value is None and field is not None:
            if field.default_factory is not None:
                out[key] = field.default_factory()
            elif field.default is not None and field.default is not PydanticUndefined:
                out[key] = field.default
            else:
                out[key] = _empty_for_annotation(field.annotation)
        else:
            out[key] = value
    return out


def _empty_for_annotation(annotation: Any) -> Any:
    origin = get_origin(annotation)
    if origin is list:
        return []
    if origin is dict:
        return {}
    return ""


def validate_output(model: type[BaseModel], payload: dict[str, Any]) -> BaseModel:
    """Pydantic is the boundary validator; raises pydantic.ValidationError."""
    return model.model_validate(normalize_nulls(model, payload))
