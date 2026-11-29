"""Agent output schemas. Each extends AgentOutput (summary/assumptions/warnings…)."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.ai.schemas.base import AgentOutput


class RuntimeProbeOutput(AgentOutput):
    """Smoke-test artifact: proves provider, schema validation and trace end to end."""

    echo: str = Field(description="回显输入里的主题词，用于人工确认上下文传递正确。")
    context_seen: list[str] = Field(
        default_factory=list,
        description="实际读取到的上下文条目名称（用于验证 Context Builder 是否按需装配）。",
    )
    provider_ok: bool = True


class BrandProfileDraft(AgentOutput):
    """Brand DNA proposal. Only a human approval promotes it to canonical."""

    brand_name: str = ""
    identity: dict[str, str] = Field(default_factory=dict)
    positioning: str = ""
    audience: str = ""
    pain_points: list[str] = Field(default_factory=list)
    value_proposition: str = ""
    products_services: list[str] = Field(default_factory=list)
    brand_voice: list[str] = Field(default_factory=list)
    content_style: list[str] = Field(default_factory=list)
    proof_points: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    goals: list[str] = Field(default_factory=list)
    platform_preferences: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)


class BrandInterviewTurn(AgentOutput):
    next_question: str
    purpose: str
    optional: bool = True
    progress: Literal["start", "continue", "ready"] = "continue"
