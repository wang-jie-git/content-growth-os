"""Regression tests for provider schema strictness.

Bug found 2026-11-29 against Agnes: with a non-strict schema (fields with defaults
left out of ``required``) the provider omitted list/string fields, pydantic silently
applied the empty default, and the system persisted a Brand DNA that looked
"computed" while key sections were silently blank.
"""

from __future__ import annotations

import pytest as _pytest
from pydantic import ValidationError

from app.ai.schemas.agent_outputs import BrandProfileDraft, RuntimeProbeOutput
from app.ai.schemas.base import normalize_nulls, to_json_schema, validate_output


def test_strict_schema_requires_every_property() -> None:
    schema = to_json_schema(BrandProfileDraft)
    properties = schema["properties"]
    assert set(schema["required"]) == set(properties), "every field must be required in strict mode"
    assert schema["additionalProperties"] is False
    for spec in properties.values():
        if "type" in spec:
            assert "null" in spec["type"] or spec["type"] == "null", spec
        else:
            assert any(o.get("type") == "null" for o in spec["anyOf"]), spec


def test_null_from_provider_becomes_typed_empty_value() -> None:
    raw = {
        "summary": "草稿",
        "positioning": None,
        "audience": None,
        "brand_voice": None,
        "pain_points": None,
        "identity": None,
    }
    model = BrandProfileDraft.model_validate(normalize_nulls(BrandProfileDraft, raw))
    assert model.audience == ""
    assert model.brand_voice == []
    assert model.pain_points == []
    assert model.identity == {}
    # and completeness scoring then correctly reports the gap instead of pretending it is filled
    from app.domains.brands.dna import completeness

    comp = completeness(model.model_dump())
    assert "目标受众" in comp["essential_missing"]
    assert "品牌语气" in comp["essential_missing"]
    assert comp["ready"] is False


def test_non_null_values_survive_normalization() -> None:
    probe = RuntimeProbeOutput.model_validate(
        normalize_nulls(RuntimeProbeOutput, {"summary": "ok", "echo": "服装店升级实战", "context_seen": ["workspace"]})
    )
    assert probe.echo == "服装店升级实战"
    assert probe.context_seen == ["workspace"]


def test_json_encoded_items_are_repaired_before_validation() -> None:
    """Observed on Agnes: list-of-objects arrived with each object as a JSON string."""
    from app.ai.schemas.agent_outputs import ContentStrategyDraft

    pillar = {
        "key": "fit",
        "name": "版型踩坑",
        "description": "拆解版型问题",
        "objective": "education",
        "target_audience": "梨形身材职场女性",
        "formats": ["短视频"],
        "example_angles": ["胯宽不是缺点"],
    }
    raw = {
        "summary": "s",
        "goal": "sales",
        "audience": "38-50 岁职场女性",
        "positioning_angle": "a",
        "message": "m",
        "pillars": [__import__("json").dumps(pillar, ensure_ascii=False), __import__("json").dumps(pillar, ensure_ascii=False)],
        "formats": ["短视频"],
        "cadence": "每周 2 条",
        "success_metrics": ["需建立基线：到店咨询数"],
        "risks": ["产能不足"],
        "research_refs": [],
    }
    model = validate_output(ContentStrategyDraft, raw)
    assert len(model.pillars) == 2
    assert model.pillars[0].key == "fit"
    assert model.pillars[0].example_angles == ["胯宽不是缺点"]


def test_unrepairable_shape_still_fails_loudly() -> None:
    from app.ai.schemas.agent_outputs import ContentStrategyDraft

    raw = {"summary": "s", "pillars": "这不是 JSON", "goal": "sales"}
    with _pytest.raises(ValidationError):
        validate_output(ContentStrategyDraft, raw)
