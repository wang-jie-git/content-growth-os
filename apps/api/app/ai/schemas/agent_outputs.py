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


class BrandProfileDraft(AgentOutput):
    """Brand DNA proposal. Only a human approval promotes it to canonical.

    Field descriptions are part of the provider-facing JSON schema, so they double
    as generation instructions.
    """

    brand_name: str = Field("", description="品牌名，必须与资料一致")
    identity: dict[str, str] = Field(default_factory=dict, description="键值对：行业、所在地、主营品类等确定性事实")
    positioning: str = Field("", description="一句话定位：什么赛道、为谁、凭什么")
    audience: str = Field("", description="目标受众的具体画像")
    pain_points: list[str] = Field(default_factory=list, description="受众真实的困扰，尽量用他们自己的话")
    value_proposition: str = Field("", description="顾客视角的核心好处")
    products_services: list[str] = Field(default_factory=list, description="具体卖什么、价格带、服务边界")
    brand_voice: list[str] = Field(default_factory=list, description="可执行的说话方式要点")
    content_style: list[str] = Field(default_factory=list, description="可执行的内容风格要点")
    proof_points: list[str] = Field(default_factory=list, description="真实可查的凭据；没有则留空数组")
    constraints: list[str] = Field(default_factory=list, description="不能说的话、做不到的承诺")
    goals: list[str] = Field(default_factory=list, description="6–12 个月经营目标")
    platform_preferences: list[str] = Field(default_factory=list, description="主战场平台与原因")
    unknowns: list[str] = Field(default_factory=list, description="资料无法确认、需要用户补充的项")


class BrandInterviewTurn(AgentOutput):
    next_question: str
    purpose: str
    optional: bool = True
    progress: Literal["start", "continue", "ready"] = "continue"
