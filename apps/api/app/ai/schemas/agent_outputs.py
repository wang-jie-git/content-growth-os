"""Agent output schemas. Each extends AgentOutput (summary/assumptions/warnings…)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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


class StrategyPillarDraft(BaseModel):
    """Mirror of domains.projects.strategy.StrategyPillar (kept separate so the AI
    layer never imports domain code). A test asserts both stay in sync."""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(description="英文小写键，如 fit-problems")
    name: str = Field(description="中文支柱名，如 版型踩坑")
    description: str = Field(description="这个支柱长期讲什么、为什么与品牌相关")
    objective: str = Field(description="内容目标：awareness/engagement/leads/sales/education/community/other")
    target_audience: str = Field(description="这个支柱具体对谁说话")
    formats: list[str] = Field(description="适合的内容格式")
    example_angles: list[str] = Field(description="2-4 个示例选题角度，不是完整选题")
    objective_code: str = Field(
        "",
        description="内容目标代码：awareness/engagement/leads/sales/education/community/other（由系统按 objective 归类，可留空）",
    )


class ContentStrategyDraft(AgentOutput):
    goal: str = Field(description="策略目标，一句话：做完这套内容，业务上要发生什么变化")
    audience: str = Field(description="受众描述，必须来自品牌 DNA 或项目设定")
    positioning_angle: str = Field(description="在这个项目里切入的角度")
    message: str = Field(description="贯穿所有内容的核心信息")
    pillars: list[StrategyPillarDraft] = Field(description="3-5 个互不重叠的内容支柱")
    formats: list[str] = Field(description="主力内容格式")
    cadence: str = Field(description="发布节奏，如「每周 3 条短视频 + 1 篇图文」")
    success_metrics: list[str] = Field(description="可观测指标；没有基线就写「需建立基线」")
    risks: list[str] = Field(description="执行风险")
    research_refs: list[str] = Field(description="引用的资料来源；无外部检索时填空数组")


class ResearchFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim: str = Field(description="一条结论或观察")
    evidence: str = Field(description="支撑它的依据；若来自常识推断，写「内部推断」")
    source: str | None = Field(description="来源描述或 URL；没有来源必须为 null")
    relevance: str = Field(description="对当前品牌/项目的相关性说明")
    confidence: str = Field(description="high / medium / low")


class ResearchBriefDraft(AgentOutput):
    findings: list[ResearchFinding] = Field(description="研究结论，必须区分有来源与内部推断")
    key_points: list[str] = Field(description="可直接用于内容的要点")
    sources_used: list[str] = Field(description="实际使用的来源 URL；只能用系统提供的检索结果里的 URL")
    research_available: bool = Field(description="本次是否真的使用了外部检索")
    mode: str = Field(description="grounded（有可靠来源）/ weak（来源薄弱，只能称初步观察）/ none（没有可用来源）")


class StrategyReviewDraft(AgentOutput):
    scores: dict[str, int] = Field(description="维度评分 0–5：目标清晰度、受众相关性、支柱区分度、可执行性、品牌一致性")
    verdict: str = Field(description="pass / revise / block")
    findings: list[str] = Field(description="发现的问题")
    revision_priorities: list[str] = Field(description="按优先级排序的修改建议")
    blocking_issues: list[str] = Field(description="必须解决才能执行的问题；没有则为空数组")
    strengths: list[str] = Field(default_factory=list, description="值得保留的优点，避免改稿时把对的也改掉")


class ScriptReviewDraft(AgentOutput):
    """A script quality proposal, not an approval. It is attached to one exact version."""

    scores: dict[str, int] = Field(
        description="维度评分 0–5：钩子、受众相关性、价值密度、结构、品牌一致性、事实完整性、CTA、可执行性"
    )
    verdict: Literal["pass", "revise", "block"] = Field(description="pass / revise / block")
    findings: list[str] = Field(description="发现的具体问题；引用脚本原句说明问题在哪")
    revision_priorities: list[str] = Field(description="按优先级排序的修改建议")
    blocking_issues: list[str] = Field(description="必须解决才能生产/发布的问题；没有则为空数组")
    strengths: list[str] = Field(default_factory=list, description="值得保留的优点，避免改稿时把对的也改掉")


class TopicScores(BaseModel):
    model_config = ConfigDict(extra="forbid")

    audience_fit: int = Field(description="受众贴合度 0–5：这条选题是不是这个受众真的会停下来看的")
    strategy_fit: int = Field(description="策略贴合度 0–5：是否直接服务策略目标与所在支柱")
    hook_strength: int = Field(description="钩子强度 0–5：前 3 秒/标题能否让人停下")
    originality: int = Field(description="原创度 0–5：是否与已有内容或同行常见说法重复")
    feasibility: int = Field(description="可执行度 0–5：现有产能与约束（如不出镜）下能不能做出来")


class TopicProposal(BaseModel):
    """Blueprint §7.9 field names, so the topic contract never drifts from the schema."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(description="选题标题，具体到可以直接写稿，不要「穿搭技巧」这类泛指")
    premise: str = Field(description="前提假设：这条选题成立所依赖的判断")
    audience_pain: str = Field(description="它解决的那个具体困扰，尽量用受众自己的话说")
    content_goal: str = Field(description="内容目标：awareness/engagement/leads/sales/education/community")
    format: str = Field(description="内容格式：short_video / image_text / long_post")
    hook_idea: str = Field(description="开场钩子，一句话，必须具体（数字、场景、反差）")
    key_points: list[str] = Field(description="3–5 个要点，写清这条内容要讲哪几件事")
    evidence_notes: list[str] = Field(description="可用的可信凭据；没有就填空数组，严禁编造数据")
    cta: str = Field(description="行动号召，具体到动作")
    pillar_key: str = Field(description="所属内容支柱的 key，必须来自给定支柱列表")
    scores: TopicScores
    score_rationale: str = Field(description="打分理由，一句话说清扣分点在哪")


class TopicBatchDraft(AgentOutput):
    topics: list[TopicProposal] = Field(description="一批选题，彼此必须真的不同")


class ScriptSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beat: str = Field(description="这一段的作用：钩子/痛点/证明/方法/行动")
    seconds: int = Field(description="这一段占用的秒数")
    voiceover: str = Field(description="口播原文，直接可念；没有口播就填空字符串")
    visual: str = Field(description="画面怎么拍：景别、动作、道具；必须能在店内用手机拍出来")
    on_screen_text: str = Field(description="这一段屏幕上的文字，没有就填空字符串")


class ScriptDraft(AgentOutput):
    """Blueprint §7.11 content_json."""

    title: str = Field(description="最终标题；可以改写选题标题，但必须同样具体")
    hook: str = Field(description="开场钩子，前 3 秒要念完，必须具体")
    outline: list[str] = Field(description="3–5 条大纲")
    script_sections: list[ScriptSection] = Field(description="按时间顺序的分段脚本")
    voiceover: str = Field(description="完整口播稿，按顺序串起所有段落")
    on_screen_text: list[str] = Field(description="全片屏幕文字清单")
    caption: str = Field(description="发布文案，符合平台习惯")
    hashtags: list[str] = Field(description="3–6 个话题标签，不带 # 号")
    cta: str = Field(description="行动号召，具体到动作")
    notes: str = Field(description="拍摄注意事项、合规红线")
    target_duration_seconds: int = Field(description="目标总时长（秒）")


class ScriptVariantItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(description="版本标签，如「版本 A：强反差开场」")
    angle: str = Field(description="切入角度说明")
    title: str = Field(description="该版本的标题")
    hook: str = Field(description="前 3 秒开场钩子")
    script_sections: list[ScriptSection] = Field(description="按时间顺序的分段脚本")
    cta: str = Field(description="行动号召")
    notes: str = Field(description="适用场景或拍摄提醒")


class ScriptVariantsDraft(AgentOutput):
    """Multiple script variants for comparison without overwriting user edits."""

    variants: list[ScriptVariantItem] = Field(description="2–4 个不同切入角度或开场钩子的脚本变体")


class ShotItem(BaseModel):
    """Blueprint §6 Production Director: shot, duration, dialogue, visual, framing, B-roll."""

    model_config = ConfigDict(extra="forbid")

    shot: str = Field(description="镜头编号与内容，如「镜头1：软尺绕臀围」")
    duration: int = Field(description="该镜头秒数")
    dialogue: str = Field(description="这一镜的口播/同期声，没有就填空字符串")
    visual: str = Field(description="画面内容")
    framing: str = Field(description="景别与机位，如「俯拍特写」「平视中景」")
    b_roll: str = Field(description="可搭配的空镜；没有就填空字符串")


class ProductionPlanDraft(AgentOutput):
    """Blueprint §7.12 plan_json."""

    shoot_mode: str = Field(description="拍摄方式，如「手机固定机位 + 手部特写」")
    estimated_duration: int = Field(description="预计总时长（秒）")
    locations: list[str] = Field(description="拍摄地点，必须是店内现有场地")
    props: list[str] = Field(description="需要的道具，必须是店里现成的东西")
    shot_list: list[ShotItem] = Field(description="按拍摄顺序的镜头清单")
    b_roll: list[str] = Field(description="可补拍的空镜")
    edit_notes: str = Field(description="剪辑注意事项")
    subtitle_notes: str = Field(description="字幕样式与节奏说明")
    cover_idea: str = Field(description="封面想法")


class InsightFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    statement: str = Field(description="完整的句子，指标名写进句子里，如「近 7 天总播放量为 15 次」")
    metric: str = Field(description="对应指标名，如 views / completion_rate")
    value: str = Field(description="数值，原样引用，不要换算")


class InsightHypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    statement: str = Field(description="一个可被证伪的推测，不是结论")
    test: str = Field(description="怎样用数据验证它")
    confidence: str = Field(description="low / medium / high")


class InsightRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str = Field(description="下一步具体动作")
    reason: str = Field(description="依据哪条事实或假设")
    evidence: list[str] = Field(description="引用的指标或结论；没有依据就填空数组")


class GrowthReviewDraft(AgentOutput):
    """Blueprint §7.20 insights: facts / hypotheses / recommendations kept separate."""

    title: str = Field(description="一句话概括这次复盘")
    facts: list[InsightFact] = Field(description="只能来自给定数据的观察")
    hypotheses: list[InsightHypothesis] = Field(description="对事实的解释，必须可验证")
    recommendations: list[InsightRecommendation] = Field(description="下一步动作")
    confidence: str = Field(description="low / medium / high；数据不足时必须是 low")
    data_sufficiency: str = Field(description="原样回填输入的充分性等级，不要自己判断")


class DiagnosedIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symptom: str = Field(description="观察到的表面现象，必须能在数据里指到")
    cause: str = Field(description="推断的原因；标明是推断，不是已证实")
    evidence: list[str] = Field(description="支撑这个判断的指标或事实；没有就填空数组")
    severity: str = Field(description="high / medium / low")


class DiagnosisDraft(AgentOutput):
    """Diagnostician output: symptom → cause → what would prove it."""

    title: str = Field(description="一句话概括诊断")
    facts: list[InsightFact] = Field(description="数据里能直接看到的事实")
    hypotheses: list[InsightHypothesis] = Field(description="对原因的可验证推测")
    recommendations: list[InsightRecommendation] = Field(description="下一步动作")
    confidence: str = Field(description="low / medium / high")
    data_sufficiency: str = Field(description="原样回填输入的充分性等级")
    issues: list[DiagnosedIssue] = Field(description="按严重程度排序的问题清单，最多 5 条")


class KnowledgeProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str = Field(description="brand / audience / creative / production / performance")
    title: str = Field(description="一条可复用的经验，一句话")
    body: str = Field(description="具体到什么情况下适用、为什么成立")
    confidence: str = Field(description="low / medium / high")
    evidence: list[str] = Field(description="来自哪些事实或洞察")


class KnowledgeExtraction(AgentOutput):
    """Knowledge Curator output: proposals only, always awaiting human approval."""

    proposals: list[KnowledgeProposal] = Field(description="最多 5 条，宁可少不要凑")


class BrandInterviewTurn(AgentOutput):
    next_question: str
    purpose: str
    optional: bool = True
    progress: Literal["start", "continue", "ready"] = "continue"


# ---------------------------------------------------------------- V1.1 specialist contracts
# The schemas below are deliberately small and evidence-oriented: they let each
# Blueprint §27.3 role be called for real without inventing new write permissions.


class AudienceInsight(BaseModel):
    model_config = ConfigDict(extra="forbid")

    insight: str = Field(description="对受众需求、顾虑或语言习惯的一条观察")
    evidence: list[str] = Field(description="来自用户提供的评论、访谈或资料的原文或明确索引；没有就为空")
    confidence: str = Field(description="low / medium / high；无直接证据最多 medium")


class AudienceInsightDraft(AgentOutput):
    needs: list[AudienceInsight] = Field(description="受众需求")
    pain_points: list[AudienceInsight] = Field(description="受众痛点")
    objections: list[AudienceInsight] = Field(description="购买或关注前的主要顾虑")
    language_patterns: list[str] = Field(description="受众自己的高频表达；不得编造原话")
    jobs_to_be_done: list[str] = Field(description="受众想借助内容完成的具体任务")
    hypotheses: list[str] = Field(description="尚无证据、需要验证的判断，必须明确标为假设")


class CalendarItemDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheduled_date: str = Field(description="建议日期 YYYY-MM-DD；不确定的日期必须写进 missing_information")
    content_type: str = Field(description="short_video / image_text / long_post")
    theme: str = Field(description="主题")
    pillar_key: str = Field(description="所属内容支柱 key；未知则留空")
    production_notes: str = Field(description="预计产能、依赖或冲突检查说明")
    is_proposal: bool = Field(description="本项始终为提案，需用户确认后才成为日历承诺")


class CalendarPlanDraft(AgentOutput):
    items: list[CalendarItemDraft] = Field(description="建议的日历项")
    cadence: str = Field(description="建议发布节奏")
    conflicts: list[str] = Field(description="发现的时间、产能或依赖冲突；没有则空数组")


class ExperimentDesignDraft(AgentOutput):
    hypothesis: str = Field(description="可证伪的假设")
    variable: str = Field(description="本实验只改变的一个变量")
    control: str = Field(description="对照组或比较基线")
    success_metric: str = Field(description="唯一主指标")
    time_window: str = Field(description="观察窗口")
    minimum_sample_caution: str = Field(description="样本量不足时的解释限制")
    next_action: str = Field(description="结果出来后如何判断 keep / reject / rerun")
    confounders: list[str] = Field(description="可能干扰结论的因素")


class ProductionShot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order: int = Field(description="拍摄顺序，从 1 开始")
    shot: str = Field(description="镜头内容")
    framing: str = Field(description="景别与机位")
    location: str = Field(description="店内可知的拍摄位置；未知则写 ⟦待补：…⟧")
    props: list[str] = Field(description="现有道具")
    notes: str = Field(description="执行注意")


class VisualDirectionDraft(AgentOutput):
    concept: str = Field(description="整体视觉概念")
    shots: list[ProductionShot] = Field(description="按拍摄顺序排列的镜头提案")
    cover_idea: str = Field(description="封面画面与文字")
    subtitle_style: str = Field(description="字幕风格与可读性要求")
    constraints_checked: list[str] = Field(description="已遵守的品牌视觉/出镜约束")


class PlatformCopyDraft(AgentOutput):
    title: str = Field(description="平台标题")
    caption: str = Field(description="正文/说明")
    cover_text: str = Field(description="封面文字")
    hashtags: list[str] = Field(description="带平台风格的话题词，不带 # 号")
    platform_notes: list[str] = Field(description="平台适配说明；未核实的规则必须标注未核实")
    guidance_stale: bool = Field(description="平台规则指导是否可能过期或未核实")


class RepurposedVariant(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: str = Field(description="目标平台")
    format: str = Field(description="short_video / image_text / long_post / carousel / article")
    title: str = Field(description="标题")
    body: str = Field(description="适配后的正文或脚本正文")
    source_changes: list[str] = Field(description="相对源内容做了哪些实质性改动")
    material_changes: bool = Field(description="是否改变了核心论点、事实或承诺")


class RepurposingDraft(AgentOutput):
    source_summary: str = Field(description="源内容的核心论点")
    variants: list[RepurposedVariant] = Field(description="平台/格式变体，不含自动发布动作")


class PublicationCheckItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check: str = Field(description="检查项")
    status: str = Field(description="pass / warn / block / unknown")
    evidence: str = Field(description="为什么是这个结论，或还缺什么信息")


class PublishingReadinessDraft(AgentOutput):
    items: list[PublicationCheckItem] = Field(description="资产、字幕、封面、CTA、目的地、时间、审批、权利与安全字段")
    blockers: list[str] = Field(description="必须解决的阻断项")
    ready: bool = Field(description="是否已满足所有已知检查；不知道时必须是 false")
    manual_publish_required: bool = Field(description="V1 始终为 true：由用户手工发布")


class CommunityTheme(BaseModel):
    model_config = ConfigDict(extra="forbid")

    theme: str = Field(description="评论/反馈中的主题")
    examples: list[str] = Field(description="用户提供的原文或明确引用")
    frequency_note: str = Field(description="样本里出现了多少次；不能据此推断总体比例")
    follow_up_angle: str = Field(description="可转化为跟进内容的选题角度")


class CommunityInsightDraft(AgentOutput):
    themes: list[CommunityTheme] = Field(description="反复出现的主题")
    objections: list[str] = Field(description="用户反馈中出现过的异议")
    questions: list[str] = Field(description="用户提出的问题")
    sentiment_note: str = Field(description="谨慎的情感概括，注明样本局限")
    data_supplied: bool = Field(description="是否真的提供了评论/反馈数据")


class ExperimentEvaluationDraft(AgentOutput):
    outcome: str = Field(description="结果事实，区分达标、未达标与样本不足")
    sample_size_note: str = Field(description="样本量与局限")
    confounders: list[str] = Field(description="观察到或可能存在的干扰因素")
    confidence: str = Field(description="low / medium / high")
    decision: str = Field(description="keep / reject / rerun")
    reusable_learning: str = Field(description="可复用经验；证据不足时写为什么不能沉淀")


class SystemQualityFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    area: str = Field(description="task_completion / schema / source_integrity / policy / tool_use / error_pattern")
    finding: str = Field(description="具体发现")
    evidence: list[str] = Field(description="对应的任务、事件或确定性检查")
    severity: str = Field(description="low / medium / high")


class QualityAuditDraft(AgentOutput):
    findings: list[SystemQualityFinding] = Field(description="系统质量发现")
    regression_cases: list[str] = Field(description="建议加入回归集的场景；不得自动修改生产 prompt")
    health_score: int = Field(description="0–100 的确定性检查摘要分，仅作为诊断输入")


class DirectorActionProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str = Field(
        description=(
            "仅限 director.ACTIONS 中已登记的动作：strategy / topics / script / production / "
            "growth_review / diagnose / knowledge / script_review / audience / calendar / "
            "experiment / visual / repurpose / platform_format / community / quality_audit / "
            "trend_research / competitor_analysis"
        )
    )
    objective: str = Field(description="执行目标")
    reason: str = Field(description="为什么选择这个已登记动作")
    assumptions: list[str] = Field(description="执行前必须让人知道的假设")


class ContentDirectorDraft(AgentOutput):
    """A recommendation among registered workflows, never a new topology."""

    proposals: list[DirectorActionProposal] = Field(description="最多 3 个建议动作；每个都需人工批准")
    conflicts: list[str] = Field(description="目标之间或与已知约束的冲突")
    recommended_next: str = Field(description="最建议先做哪一个动作及原因")


class WorkflowHIntentDraft(AgentOutput):
    """Natural-language intake: classification only, never a workflow or topology.

    The domain layer maps ``action`` through the closed Director allowlist and maps
    ``dynamic`` to the server-derived deterministic draft. The model cannot supply a
    workflow key, dependencies, an Agent key or a content UUID.
    """

    model_config = ConfigDict(extra="forbid")

    kind: Literal["action", "dynamic", "clarification", "blocked"] = Field(
        description="action=单个已登记动作；dynamic=交给有界动态草案；clarification=缺少必要信息；blocked=请求越界或不可执行"
    )
    action: str | None = Field(
        default=None,
        description="仅 kind=action 时填写，必须来自服务端提供的已登记动作清单；否则为 null",
    )
    dynamic_mode: Literal["auto", "content", "growth"] | None = Field(
        default=None,
        description="仅 kind=dynamic 时填写草案聚焦模式；否则为 null",
    )
    objective: str | None = Field(
        default=None,
        description="kind=action 或 dynamic 时，用一句可审阅的目标复述用户意图；clarification/blocked 时为 null",
    )
    reason: str = Field(description="为什么这样分类；不得声称动作已经执行、批准或发布")
    missing_fields: list[str] = Field(
        default_factory=list,
        description="kind=clarification 时列出缺少的绑定，只允许 project_id / content_id / instruction",
    )
