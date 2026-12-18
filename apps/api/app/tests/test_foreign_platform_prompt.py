"""Foreign-trade platform-format prompt contract.

The v2 prompt gives platform-specific expression guidance while keeping uncertain
platform rules explicitly unverified and preserving the human-review boundary.
"""

from __future__ import annotations

from app.ai.agent_registry import AGENTS
from app.ai.prompts.templates import PROMPTS, get_prompt

FOREIGN_PLATFORMS = (
    "tiktok",
    "facebook",
    "youtube",
    "instagram",
    "reddit",
    "linkedin",
    "website",
)


def test_platform_format_advisor_uses_v2_prompt() -> None:
    assert AGENTS["platform_format_advisor"].prompt_version == "v2"


def test_platform_format_v2_contains_all_foreign_platforms() -> None:
    prompt = get_prompt("platform_format", "v2")
    for platform in FOREIGN_PLATFORMS:
        assert f"- {platform}：" in prompt


def test_platform_format_v2_keeps_unverified_and_human_review_guards() -> None:
    prompt = get_prompt("platform_format", "v2")
    assert "未核实" in prompt
    assert "人工审批前的提案，不是发布动作" in prompt
    assert "不承诺 API 自动发布" in prompt
    assert "不得补造认证、销量、评价" in prompt


def test_platform_format_v1_is_preserved_for_existing_tasks() -> None:
    assert "v1" in PROMPTS["platform_format"]
    assert "v2" in PROMPTS["platform_format"]
