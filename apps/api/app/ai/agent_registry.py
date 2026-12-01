"""Agent registry manifest — the in-code source of truth for Phase 1 agents.

Every Agent that can run must appear here. Registering an Agent is not permission
to add tools: ``allowed_tools`` defaults to read-only tools.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.ai.schemas.agent_outputs import (
    BrandInterviewTurn,
    BrandProfileDraft,
    ContentStrategyDraft,
    DiagnosisDraft,
    GrowthReviewDraft,
    KnowledgeExtraction,
    ProductionPlanDraft,
    ResearchBriefDraft,
    RuntimeProbeOutput,
    ScriptDraft,
    ScriptReviewDraft,
    ScriptVariantsDraft,
    StrategyReviewDraft,
    TopicBatchDraft,
)
from app.ai.tool_registry import unavailable_reason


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
    requires_tools: tuple[str, ...] = ()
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
        context_profile={"sections": ["workspace", "brand"]},
        max_tokens=3000,
        human_review_policy="L1",
    ),
    "content_researcher": AgentSpec(
        key="content_researcher",
        name="研究 Agent",
        description="在有真实检索工具时组织研究证据；未配置检索时明确声明只能头脑风暴，不得声称研究。",
        category="intelligence",
        task_types=("research_brief",),
        output_schema=ResearchBriefDraft,
        artifact_type="research_brief",
        allowed_tools=("search_web", "read_brand_context"),
        # If search is configured but unavailable, the plan skips this step with a reason
        # instead of producing a "research" artifact that contains no research.
        requires_tools=("search_web",),
        context_profile={"sections": ["workspace", "brand", "project"]},
        timeout_seconds=240,
        max_tokens=2500,
        human_review_policy="L1",
    ),
    "content_strategist": AgentSpec(
        key="content_strategist",
        name="内容策略 Agent",
        description="把品牌 DNA 与项目目标转成可执行的内容策略、支柱与指标；必须有已批准的品牌 DNA。",
        category="core",
        task_types=("strategy_generate",),
        output_schema=ContentStrategyDraft,
        artifact_type="project_strategy_draft",
        allowed_tools=("read_brand_context", "read_workspace_summary"),
        context_profile={"sections": ["workspace", "brand", "project"]},
        max_tokens=4000,
        human_review_policy="L1",
    ),
    "topic_planner": AgentSpec(
        key="topic_planner",
        name="选题 Agent",
        description="在已批准策略与内容支柱下批量产出差异化选题，带打分与理由；不编造数据。",
        category="core",
        task_types=("topic_generate",),
        output_schema=TopicBatchDraft,
        artifact_type="topic_batch",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "brand", "project"]},
        max_tokens=4000,
        human_review_policy="L1",
    ),
    "script_writer": AgentSpec(
        key="script_writer",
        name="脚本 Agent",
        description="把选题写成可直接开拍的结构化脚本，并支持局部优化与多版本对比。事实缺失处留占位符。",
        category="creative",
        task_types=("script_generate", "script_action", "script_variants"),
        output_schema=ScriptDraft,
        artifact_type="content_script_draft",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "brand", "project", "content_script"]},
        max_tokens=4000,
        human_review_policy="L1",
    ),
    "production_director": AgentSpec(
        key="production_director",
        name="拍摄方案 Agent",
        description="把已批准的脚本翻译成可执行的拍摄方案：镜头清单、场地、道具、剪辑与字幕说明。",
        category="creative",
        task_types=("production_plan",),
        output_schema=ProductionPlanDraft,
        artifact_type="production_plan",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "brand", "project", "content_script"]},
        max_tokens=3500,
        human_review_policy="L1",
    ),
    "growth_analyst": AgentSpec(
        key="growth_analyst",
        name="增长分析师",
        description="基于真实指标做复盘，严格区分事实/假设/建议；数据不足时只描述事实。",
        category="analysis",
        task_types=("growth_review",),
        output_schema=GrowthReviewDraft,
        artifact_type="growth_review",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "project", "metrics"]},
        max_tokens=3000,
        human_review_policy="L2",
    ),
    "diagnostician": AgentSpec(
        key="diagnostician",
        name="诊断 Agent",
        description="从真实指标里找出问题：现象、可能原因、验证方式。不给出没有依据的结论。",
        category="analysis",
        task_types=("diagnosis",),
        output_schema=DiagnosisDraft,
        artifact_type="diagnosis",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "project", "metrics", "knowledge"]},
        max_tokens=3000,
        human_review_policy="L2",
    ),
    "knowledge_curator": AgentSpec(
        key="knowledge_curator",
        name="知识沉淀 Agent",
        description="从已批准的工作与复盘中提炼可复用经验。产出永远待人工批准。",
        category="analysis",
        task_types=("knowledge_extraction",),
        output_schema=KnowledgeExtraction,
        artifact_type="knowledge_proposals",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "project", "knowledge"]},
        max_tokens=2500,
        human_review_policy="L2",
    ),
    "content_auditor": AgentSpec(
        key="content_auditor",
        name="内容审计 Agent",
        description="按可见 rubric 评估产出的质量与合规性；只能给建议，不能审批或发布。",
        category="creative",
        task_types=("strategy_review", "script_review"),
        # The task runner selects the per-task-type schema below; this is the default contract.
        output_schema=StrategyReviewDraft,
        artifact_type="audit_report",
        allowed_tools=("read_brand_context",),
        # Script review must read the exact version it evaluates, so it also gets content_script.
        context_profile={"sections": ["workspace", "brand", "project", "content_script"]},
        max_tokens=2000,
        human_review_policy="L0",
    ),
}


def get_agent(key: str) -> AgentSpec:
    from app.core.errors import NotFound

    spec = AGENTS.get(key)
    if spec is None:
        raise NotFound(f"未知 Agent：{key}")
    return spec


def unavailable_tools(spec: AgentSpec) -> list[str]:
    """Registered-but-unusable tools for this agent (e.g. search without a provider)."""
    from app.ai.tool_registry import TOOLS

    out: list[str] = []
    for tool in spec.requires_tools:
        if tool in TOOLS and unavailable_reason(tool):
            out.append(unavailable_reason(tool) or tool)
    return out


def schema_for_task_type(task_type: str) -> tuple[AgentSpec, type] | None:
    for spec in AGENTS.values():
        if task_type in spec.task_types:
            if task_type == "brand_interview_turn":
                schema = BrandInterviewTurn
            elif task_type == "script_variants":
                schema = ScriptVariantsDraft
            elif task_type == "script_review":
                schema = ScriptReviewDraft
            else:
                schema = spec.output_schema
            return spec, schema
    return None
