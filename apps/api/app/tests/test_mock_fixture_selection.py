"""Mock fixtures must follow the requested output schema, not prompt wording."""

from __future__ import annotations

from app.ai.providers.mock import MockProvider
from app.ai.schemas.agent_outputs import ProductionPlanDraft, ScriptDraft, ScriptVariantsDraft
from app.ai.schemas.base import to_json_schema


def _fixture(model, label: str) -> dict:
    return MockProvider().generate_structured(
        system=label,
        user="",
        json_schema=to_json_schema(model),
    ).parsed


def test_prompt_wording_does_not_choose_the_fixture() -> None:
    # "定向局部优化" used to pin the single-script fixture regardless of schema.
    variants = _fixture(ScriptVariantsDraft, "定向局部优化")
    assert variants is not None and variants.get("variants")
    script = _fixture(ScriptDraft, "脚本变体")  # and the reverse direction
    assert script is not None and script.get("script_sections")
    plan = _fixture(ProductionPlanDraft, "定向局部优化")
    assert plan is not None and plan.get("shot_list")
