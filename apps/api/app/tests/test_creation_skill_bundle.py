from __future__ import annotations

from app.domains.skills.bundles import PLATFORM_SPECIFIC_CREATION_SKILLS_V1, STARTER_CREATION_SKILLS_V1


def test_starter_bundle_keeps_claims_layered_and_requires_human_review() -> None:
    assert len(STARTER_CREATION_SKILLS_V1) == 6
    for spec in STARTER_CREATION_SKILLS_V1:
        rubric = spec["rubric"]
        assert rubric["requires_human_review"] is True
        assert rubric["evaluation_required"] is True
        assert set(rubric["claim_levels"]) == {"facts", "advice", "unverified"}
        assert "未核实" in spec["instruction"] or "不得" in spec["instruction"]

def test_platform_bundle_keeps_platform_claims_layered_and_requires_human_review() -> None:
    assert len(PLATFORM_SPECIFIC_CREATION_SKILLS_V1) == 9
    forbidden = ("算法偏好", "流量池权重", "平台一定推荐", "固定权重", "固定触达")
    for spec in PLATFORM_SPECIFIC_CREATION_SKILLS_V1:
        assert spec["output_schema_name"] == "platform_copy"
        rubric = spec["rubric"]
        assert rubric["requires_human_review"] is True
        assert rubric["evaluation_required"] is True
        assert set(rubric["claim_levels"]) == {"facts", "advice", "unverified"}
        assert "未核实" in spec["instruction"]
        assert rubric["source_urls"] == []
        assert rubric["last_checked_at"] == "2026-12-19"
        assert rubric["applicable_platforms"]
        assert rubric["applicable_formats"]
        for item in forbidden:
            assert item not in spec["instruction"]
