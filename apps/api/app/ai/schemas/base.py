"""Base output contract shared by every agent (blueprint §10).

Each agent schema extends ``AgentOutput`` so the runtime can always surface
assumptions, missing information and warnings regardless of agent.
"""

from __future__ import annotations

import json
from typing import Any, Literal, get_args, get_origin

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


# Free-text fields that models naturally fill with prose ("建立专业信任" instead of "education").
OBJECTIVE_ALLOWED = ("awareness", "engagement", "leads", "sales", "education", "community", "other")


def _normalise_loose(payload: Any, model: type[BaseModel]) -> Any:
    """Keep prose in fields whose stored value is an enum-ish code.

    We do not reject a strategy because a pillar's objective reads "建立专业信任";
    the model's words are preserved in ``objective`` and a normalised
    ``objective_code`` is added next to it.
    """
    if not isinstance(payload, dict):
        return payload
    fields = model.model_fields
    for key, value in list(payload.items()):
        field = fields.get(key)
        if field is None:
            continue
        if key == "objective_code" or key == "objective":
            continue
        if key == "pillars" and isinstance(value, list):
            inner = _model_of_list(field.annotation)
            if inner is not None:
                payload[key] = [_normalise_loose(item, inner) for item in value]
    if "objective" in fields and "objective" in payload:
        text = _objective_text(payload["objective"])
        payload["objective"] = text
        if "objective_code" in fields:
            payload["objective_code"] = objective_code(text)
    return payload


def _model_of_list(annotation: Any) -> type[BaseModel] | None:
    item = _item_type(annotation)
    return item if isinstance(item, type) and issubclass(item, BaseModel) else None


def _objective_text(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("name") or value.get("label") or json.dumps(value, ensure_ascii=False)
    return str(value or "").strip()


def objective_code(text: str) -> str:
    """Map free text to one of the stored objective codes, best effort."""
    lowered = text.lower()
    for code in OBJECTIVE_ALLOWED:
        if code in lowered:
            return code
    mapping = {
        "认知": "awareness",
        "曝光": "awareness",
        "信任": "awareness",
        "口碑": "awareness",
        "互动": "engagement",
        "参与": "engagement",
        "线索": "leads",
        "咨询": "leads",
        "私信": "leads",
        "引流": "leads",
        "销售": "sales",
        "转化": "sales",
        "成交": "sales",
        "带货": "sales",
        "教育": "education",
        "科普": "education",
        "专业": "education",
        "社群": "community",
        "用户": "community",
    }
    for word, code in mapping.items():
        if word in text:
            return code
    # Foreign-trade prompts return English prose for objective/content_goal.
    # Map the common buyer-journey terms deterministically so the short database
    # objective_code column never receives an unchecked sentence.
    english_mapping = {
        "awareness": ("awareness", "reach", "visibility", "brand awareness", "trust", "credibility", "exposure"),
        "engagement": ("engagement", "interaction", "comment", "share", "community"),
        "leads": ("lead", "inquiry", "inquiries", "buyer", "prospect", "contact", "quote", "sourcing"),
        "sales": ("sales", "sell", "conversion", "conversion", "purchase", "order", "revenue"),
        "education": ("education", "educate", "teach", "explain", "guide", "how-to", "tutorial"),
    }
    for code, words in english_mapping.items():
        if any(word in lowered for word in words):
            return code
    return "other"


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


def _sanitize(model: type[BaseModel], payload: dict[str, Any]) -> dict[str, Any]:
    return _coerce_scalars(model, normalize_nulls(model, payload))


def _coerce_scalars(model: type[BaseModel], payload: dict[str, Any]) -> dict[str, Any]:
    """Repair the provider's *shape* mistakes before validating, deterministically.

    Observed in the wild (Agnes, strict mode): a list of objects arrives with each
    object JSON-encoded as a string, or an int arrives where a dict[str, int] is
    expected. These are mechanical, so we fix them here instead of spending a model
    retry — and if we cannot fix one, validation still fails loudly.
    """
    fields = model.model_fields
    for key, value in list(payload.items()):
        field = fields.get(key)
        if field is None or value is None:
            continue
        annotation = field.annotation
        target = _container_of(annotation)

        if target is dict:
            if isinstance(value, str):
                value = _loads_or_none(value) or value
            if isinstance(value, dict):
                payload[key] = {str(k): _as_scalar(v) for k, v in value.items()}
            continue

        if target is list:
            if isinstance(value, str):
                value = _loads_or_none(value) or value
            if not isinstance(value, list):
                continue
            item_type = _item_type(annotation)
            fixed: list[Any] = []
            for item in value:
                if isinstance(item, str) and _looks_like_json_object(item):
                    loaded = _loads_or_none(item)
                    item = loaded if loaded is not None else item
                fixed.append(item if _is_model(item_type) else _as_scalar(item))
            payload[key] = fixed
    return payload


def _container_of(annotation: Any) -> type | None:
    origin = get_origin(annotation)
    if origin in (list, dict):
        return origin
    # Optional[X] / X | None
    args = get_args(annotation)
    for arg in args:
        if get_origin(arg) in (list, dict):
            return get_origin(arg)
    return None


def _item_type(annotation: Any) -> Any:
    for candidate in (annotation, *get_args(annotation)):
        args = get_args(candidate)
        if get_origin(candidate) is list and args:
            return args[0]
    return None


def _is_model(t: Any) -> bool:
    return isinstance(t, type) and issubclass(t, BaseModel)


def _looks_like_json_object(text: str) -> bool:
    stripped = text.strip()
    return stripped.startswith("{") and stripped.endswith("}")


def _loads_or_none(text: str) -> Any:
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None


def _as_scalar(value: Any) -> Any:
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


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
    return model.model_validate(_normalise_loose(_sanitize(model, payload), model))
