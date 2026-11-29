"""Agent registry manifest — the in-code source of truth for Phase 1 agents.

Every Agent that can run must appear here. Registering an Agent is not permission
to add tools: ``allowed_tools`` defaults to read-only tools.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.ai.schemas.agent_outputs import BrandInterviewTurn, BrandProfileDraft, RuntimeProbeOutput


@dataclass(frozen=True)
class AgentSpec:
    key: str
    name: str
    description: str
    category: str
    task_types: tuple[str, ...]
    output_schema: type
    artifact_type: str
    version: str = "1.0.0"
    prompt_version: str = "v1"
    allowed_tools: tuple[str, ...] = ()
    context_profile: dict = field(default_factory=dict)
    max_retries: int = 2
    timeout_seconds: int = 180
    max_tokens: int = 3000
    human_review_policy: str = "L1"
    prohibited_actions: tuple[str, ...] = (
        "publish",
        "approve",
        "delete",
        "change_workflow_state",
        "change_permissions",
    )


AGENTS: dict[str, AgentSpec] = {
    "runtime_probe": AgentSpec(
        key="runtime_probe",
        name="运行时自检 Agent",
        description="Phase 1 用于验证模型接入、上下文装配、schema 校验与任务追踪的受控 Agent。",
        category="system",
        task_types=("runtime_probe",),
        output_schema=RuntimeProbeOutput,
        artifact_type="probe_report",
        allowed_tools=("read_workspace_summary",),
        context_profile={"sections": ["workspace", "user_request"]},
        max_tokens=800,
        human_review_policy="L1",
    ),
    "brand_strategist": AgentSpec(
        key="brand_strategist",
        name="品牌策略 Agent",
        description="负责品牌访谈与 Brand DNA 提案；未经验证的声明一律标注为 unknown。",
        category="core",
        task_types=("brand_dna_generate", "brand_interview_turn"),
        output_schema=BrandProfileDraft,
        artifact_type="brand_profile_draft",
        allowed_tools=("read_brand_context", "read_workspace_summary"),
        context_profile={"sections": ["workspace", "brand", "product_context", "user_request"]},
        max_tokens=3000,
        human_review_policy="L1",
    ),
}


def get_agent(key: str) -> AgentSpec:
    from app.core.errors import NotFound

    spec = AGENTS.get(key)
    if spec is None:
        raise NotFound(f"未知 Agent：{key}")
    return spec


def schema_for_task_type(task_type: str) -> tuple[AgentSpec, type] | None:
    for spec in AGENTS.values():
        if task_type in spec.task_types:
            schema = BrandInterviewTurn if task_type == "brand_interview_turn" else spec.output_schema
            return spec, schema
    return None
