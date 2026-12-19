"""Agent registry manifest — the in-code source of truth for Phase 1 agents.

Every Agent that can run must appear here. Registering an Agent is not permission
to add tools: ``allowed_tools`` defaults to read-only tools.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.ai.schemas.agent_outputs import (
    AudienceInsightDraft,
    BrandInterviewTurn,
    BrandProfileDraft,
    CalendarPlanDraft,
    CommunityInsightDraft,
    ContentDirectorDraft,
    ContentStrategyDraft,
    DiagnosisDraft,
    ExperimentDesignDraft,
    ExperimentEvaluationDraft,
    GrowthReviewDraft,
    KnowledgeExtraction,
    PlatformCopyDraft,
    ProductionPlanDraft,
    PublishingReadinessDraft,
    QualityAuditDraft,
    RepurposingDraft,
    ResearchBriefDraft,
    RuntimeProbeOutput,
    ScriptDraft,
    ScriptReviewDraft,
    ScriptVariantsDraft,
    StrategyReviewDraft,
    TopicBatchDraft,
    VisualDirectionDraft,
    WorkflowHIntentDraft,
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
        prompt_version="v2",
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
        description="把选题写成按平台与内容形态适配的结构化草稿，并支持局部优化与多版本对比。事实缺失处留占位符。",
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
        name="制作方案 Agent",
        description="按内容形态把已批准的脚本翻译成可执行方案：视频给镜头/场地/剪辑，图文与文章给页面或段落结构、视觉排版与封面。",
        category="creative",
        task_types=("production_plan",),
        output_schema=ProductionPlanDraft,
        artifact_type="production_plan",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "brand", "project", "content_script"]},
        max_tokens=3500,
        prompt_version="v2",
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
    # Blueprint §27.3 specialist roles. Each one is independently discoverable, routable
    # and callable through the Task Center. New roles are read-only/proposal-only and do
    # not gain approval, publishing or calendar-write permissions.
    "content_director": AgentSpec(
        key="content_director",
        name="内容总监 / 编排 Agent",
        description="理解运营目标并选择已登记的固定工作流；只提出待人工批准的计划，不能替用户批准或发布。",
        category="supervisory",
        task_types=("content_director_proposal",),
        output_schema=ContentDirectorDraft,
        artifact_type="director_proposal",
        allowed_tools=("read_brand_context", "read_workspace_summary"),
        context_profile={"sections": ["workspace", "brand", "project"]},
        max_tokens=2000,
        human_review_policy="L2",
    ),
    "workflow_h_intake": AgentSpec(
        key="workflow_h_intake",
        name="自然语言指令解析 Agent",
        description="把自然语言映射到已登记动作或有界动态草案；只生成预览，不创建计划、不执行、不绑定未显式提供的内容。",
        category="supervisory",
        task_types=("workflow_h_intent",),
        output_schema=WorkflowHIntentDraft,
        artifact_type="workflow_h_preview",
        allowed_tools=("read_brand_context", "read_workspace_summary"),
        context_profile={"sections": ["workspace", "brand", "project", "workflow_h_actions"]},
        max_tokens=1500,
        human_review_policy="L2",
    ),
    "audience_insight_agent": AgentSpec(
        key="audience_insight_agent",
        name="受众洞察 Agent",
        description="从用户提供的评论、访谈和资料中归纳需求与顾虑；证据和假设必须分开。",
        category="intelligence",
        task_types=("audience_insight",),
        output_schema=AudienceInsightDraft,
        artifact_type="audience_insight",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "brand", "project", "knowledge"]},
        max_tokens=3000,
        human_review_policy="L1",
    ),
    "trend_researcher": AgentSpec(
        key="trend_researcher",
        name="趋势与选题研究 Agent",
        description="只按用户提供的公开链接归纳趋势；无来源时明确标注头脑风暴，不编造热度。",
        category="intelligence",
        task_types=("trend_research",),
        output_schema=ResearchBriefDraft,
        artifact_type="trend_research_brief",
        allowed_tools=("search_web", "read_brand_context"),
        context_profile={"sections": ["workspace", "brand", "project", "research_sources"]},
        timeout_seconds=240,
        max_tokens=2500,
        human_review_policy="L1",
    ),
    "competitor_analyst": AgentSpec(
        key="competitor_analyst",
        name="参考账号分析 Agent",
        description="分析用户提供的公开参考链接；不复制原话，不声称能看私有数据。",
        category="intelligence",
        task_types=("competitor_analysis",),
        output_schema=ResearchBriefDraft,
        artifact_type="competitor_analysis",
        allowed_tools=("search_web", "read_brand_context"),
        context_profile={"sections": ["workspace", "brand", "project", "research_sources"]},
        timeout_seconds=240,
        max_tokens=2500,
        human_review_policy="L1",
    ),
    "calendar_planner": AgentSpec(
        key="calendar_planner",
        name="内容日历 Agent",
        description="提出排期、题材节奏与产能冲突预警；产出仅为待确认的提案。",
        category="planning",
        task_types=("calendar_plan",),
        output_schema=CalendarPlanDraft,
        artifact_type="calendar_plan_proposal",
        allowed_tools=("read_brand_context",),
        # ``schedule`` is what makes this agent able to plan at all: existing load and
        # backlog, counted from the database (ADR-0042-era gap closed).
        context_profile={"sections": ["workspace", "brand", "project", "schedule", "knowledge"]},
        max_tokens=3000,
        human_review_policy="L1",
    ),
    "experiment_planner": AgentSpec(
        key="experiment_planner",
        name="增长实验设计 Agent",
        description="设计一次只改变一个变量的可测实验，包含假设、对照、指标、窗口和局限。",
        category="planning",
        task_types=("experiment_design",),
        output_schema=ExperimentDesignDraft,
        artifact_type="experiment_design",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "brand", "project", "metrics", "knowledge"]},
        max_tokens=2500,
        human_review_policy="L1",
    ),
    "visual_director": AgentSpec(
        key="visual_director",
        name="视觉导演 Agent",
        description="把脚本转成遵守品牌出镜与店内条件限制的镜头、构图与封面提案。",
        category="creative",
        task_types=("visual_direction",),
        output_schema=VisualDirectionDraft,
        artifact_type="visual_direction",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "brand", "project", "content_script"]},
        max_tokens=3000,
        human_review_policy="L1",
    ),
    "repurposing_editor": AgentSpec(
        key="repurposing_editor",
        name="内容改编 Agent",
        description="把已批准源内容改写为平台或格式变体，保留来源可追溯性并标出实质改动。",
        category="creative",
        task_types=("content_repurpose",),
        output_schema=RepurposingDraft,
        artifact_type="repurposed_content",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "brand", "project", "content_script"]},
        max_tokens=3500,
        human_review_policy="L1",
    ),
    "platform_format_advisor": AgentSpec(
        key="platform_format_advisor",
        name="平台格式顾问 Agent",
        description="基于已知平台偏好给标题、说明、封面和话题建议；未核实的规则必须标注。",
        category="distribution",
        task_types=("platform_format",),
        output_schema=PlatformCopyDraft,
        artifact_type="platform_copy",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "brand", "project", "content_script"]},
        max_tokens=2000,
        prompt_version="v2",
        human_review_policy="L1",
    ),
    "publishing_checklist_agent": AgentSpec(
        key="publishing_checklist_agent",
        name="发布就绪检查 Agent",
        description="检查资产、封面、CTA、审批与目的地等字段并列出阻断项；V1 不自动发布。",
        category="distribution",
        task_types=("publishing_readiness",),
        output_schema=PublishingReadinessDraft,
        artifact_type="publishing_readiness",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "brand", "project", "content_script"]},
        max_tokens=2000,
        human_review_policy="L0",
    ),
    "community_insight_agent": AgentSpec(
        key="community_insight_agent",
        name="社区反馈 Agent",
        description="只分析用户提供的评论和反馈，归纳主题与异议；没有数据时不得虚构评论或情绪。",
        category="intelligence",
        task_types=("community_insight",),
        output_schema=CommunityInsightDraft,
        artifact_type="community_insight",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "brand", "project", "knowledge"]},
        max_tokens=3000,
        human_review_policy="L1",
    ),
    "experiment_evaluator": AgentSpec(
        key="experiment_evaluator",
        name="实验复盘 Agent",
        description="按登记假设和指标评估实验结果，说明样本局限与混杂因素，并给出 keep/reject/rerun。",
        category="analysis",
        task_types=("experiment_evaluation",),
        output_schema=ExperimentEvaluationDraft,
        artifact_type="experiment_evaluation",
        allowed_tools=("read_brand_context",),
        context_profile={"sections": ["workspace", "brand", "project", "metrics", "knowledge"]},
        max_tokens=2500,
        human_review_policy="L2",
    ),
    "ai_quality_auditor": AgentSpec(
        key="ai_quality_auditor",
        name="AI 质量审计 Agent",
        description="基于真实任务、运行与事件记录做系统级质量检查；只提出回归用例，不能修改生产 prompt。",
        category="system",
        task_types=("ai_quality_audit",),
        output_schema=QualityAuditDraft,
        artifact_type="system_quality_report",
        allowed_tools=("read_workspace_summary",),
        context_profile={"sections": ["workspace", "project", "quality_evidence"]},
        max_tokens=2500,
        human_review_policy="L1",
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
            elif task_type == "workflow_h_intent":
                schema = WorkflowHIntentDraft
            else:
                schema = spec.output_schema
            return spec, schema
    return None
