"""Mock fixtures must follow the requested output schema, not prompt wording."""

from __future__ import annotations

from app.ai.providers.mock import MockProvider
from app.ai.schemas.agent_outputs import DiagnosisDraft, ProductionPlanDraft, ScriptDraft, ScriptVariantsDraft
from app.ai.schemas.base import to_json_schema
from app.domains.evals.service import _eval_fixture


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


def test_explicit_canned_fixture_overrides_schema_fixture() -> None:
    schema = to_json_schema(DiagnosisDraft)
    fallback = MockProvider().generate_structured(system="", user="", json_schema=schema).parsed
    assert fallback is not None

    canned = _eval_fixture("diagnosis")
    assert canned is not None and "title" in canned
    explicit = MockProvider(canned=canned).generate_structured(system="", user="", json_schema=schema).parsed
    assert explicit == canned
    assert explicit != fallback
