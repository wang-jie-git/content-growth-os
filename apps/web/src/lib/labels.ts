/**
 * 界面中文词表。
 *
 * 数据库里存的是稳定的英文键（agent_key / task_type / status / artifact_type），
 * 它们会被日志、API、脚本引用，不能翻译。但界面上不该出现它们：
 * 运营者打开工作台是为了「AI 帮我做了什么」，不是读 agent_key。
 *
 * 这里只做显示层映射，后端契约不变；遇到未登记的键回退到原值，
 * 这样新增 agent 时不会白屏，只会先显示英文待补。
 */

/** agent_key → 中文名（与 apps/api/app/ai/agent_registry.py 的 name 保持一致） */
export const AGENT_LABELS: Record<string, string> = {
  topic_planner: '选题策划',
  script_writer: '脚本撰写',
  content_researcher: '资料研究',
  content_strategist: '内容策略',
  content_auditor: '内容审核',
  brand_strategist: '品牌策略',
  diagnostician: '问题诊断',
  growth_analyst: '增长复盘',
  production_director: '制作方案',
  knowledge_curator: '经验沉淀',
  runtime_probe: '系统自检',
  repurposing_editor: '内容改编',
  platform_format_advisor: '平台格式顾问',
  publishing_checklist_agent: '发布就绪检查',
  community_insight_agent: '社区反馈洞察',
  experiment_evaluator: '实验复盘',
  ai_quality_auditor: 'AI 质量审计',
  content_director: '内容编排',
  workflow_h_intake: '工作流入口',
  audience_insight_agent: '受众洞察',
  trend_researcher: '趋势研究',
  competitor_analyst: '参考账号分析',
  calendar_planner: '内容日历',
  experiment_planner: '实验设计',
  visual_director: '视觉分镜',
}

/** task_type → 中文动作名 */
export const TASK_TYPE_LABELS: Record<string, string> = {
  topic_generate: '生成选题',
  script_generate: '撰写脚本',
  research_brief: '检索资料',
  strategy_generate: '生成策略',
  strategy_review: '审计策略',
  brand_dna_generate: '生成品牌档案',
  brand_interview_turn: '品牌访谈',
  diagnosis: '经营诊断',
  growth_review: '增长复盘',
  production_plan: '生成制作方案',
  knowledge_extraction: '沉淀经验',
  runtime_probe: '系统自检',
  content_director_proposal: '编排提案',
  audience_insight: '受众洞察',
  trend_research: '趋势研究',
  competitor_analysis: '参考账号分析',
  calendar_plan: '内容日历提案',
  experiment_design: '实验设计',
  visual_direction: '视觉分镜',
  content_repurpose: '内容改编',
  platform_format: '平台格式建议',
  publishing_readiness: '发布就绪检查',
  community_insight: '社区反馈洞察',
  experiment_evaluation: '实验复盘',
  ai_quality_audit: 'AI 质量审计',
  script_action: '脚本局部优化',
  script_variants: '生成脚本变体',
  script_review: '审核脚本',
}

/** 任务状态 */
export const TASK_STATUS_LABELS: Record<string, string> = {
  queued: '排队中',
  running: '执行中',
  succeeded: '已完成',
  failed: '失败',
  cancelled: '已取消',
}

/** 产出物类型 */
export const ARTIFACT_LABELS: Record<string, string> = {
  topic_batch: '选题批次',
  content_script_draft: '脚本草稿',
  brand_profile_draft: '品牌档案草稿',
  project_strategy_draft: '策略草稿',
  strategy_review: '策略审计意见',
  research_brief: '研究简报',
  diagnosis: '诊断报告',
  growth_review: '增长复盘',
  production_plan: '制作方案',
  knowledge_proposals: '经验提案',
  probe_report: '自检报告',
  director_proposal: '编排提案',
  audience_insight: '受众洞察',
  trend_research_brief: '趋势研究简报',
  calendar_plan: '内容日历提案',
  experiment_design: '实验设计',
  visual_direction: '视觉分镜',
  content_repurpose: '内容改编',
  platform_copy: '平台格式建议',
  publishing_readiness: '发布就绪检查',
  community_insight: '社区反馈洞察',
  experiment_evaluation: '实验复盘',
  system_quality_report: 'AI 质量报告',
  audit_report: '内容审核意见',
  content_script_variants: '脚本变体',
}

/** 上下文装配加载的章节 */
export const CONTEXT_SECTION_LABELS: Record<string, string> = {
  product_rules: '通用规则',
  workspace: '工作区',
  user: '当前用户',
  agent_contract: '智能体职责约定',
  content_id: '内容标识',
  project_id: '项目标识',
  project: '项目信息',
  project_brief: '项目简报',
  brand_id: '品牌标识',
  brand: '品牌信息',
  brand_brief: '品牌简报',
  research: '研究结果',
  requested: '任务要求',
  research_mode: '检索模式',
  research_sources: '检索来源',
  user_instruction: '用户指示',
  memory: '知识记忆与来源',
}

export const contextSectionLabel = (key?: string | null) => pick(CONTEXT_SECTION_LABELS, key)

/** 脚本分段（beat）——模型按固定键返回 */
export const BEAT_LABELS: Record<string, string> = {
  hook: '开场钩子',
  context: '情境铺陈',
  problem: '问题呈现',
  solution: '解决方案',
  proof: '效果证明',
  closing: '收尾引导',
  cta: '行动号召',
}

export const beatLabel = (key?: string | null) => pick(BEAT_LABELS, key)

/** 技能键 → 中文名。只用于界面显示；API、日志、提示词中的 skill_key 保持英文稳定键。 */
export const SKILL_LABELS: Record<string, string> = {
  'brand-dna-interview': '品牌档案访谈',
  'audience-painpoint-extraction': '受众痛点提炼',
  'content-pillar-design': '内容支柱设计',
  'trend-research-with-sources': '带来源趋势研究',
  'reference-account-analysis': '参考账号分析',
  'topic-generation-and-scoring': '选题生成与评分',
  'hook-pattern-analysis': '钩子模式分析',
  'short-video-script-structure': '短视频脚本结构',
  'storytelling-structure': '故事型内容结构',
  'product-demo-script': '产品演示脚本',
  'educational-content-script': '科普内容脚本',
  'founder-story-script': '创始人故事脚本',
  'wardrobe-style-transformation-script': '穿搭改造脚本',
  'storyboard-generation': '分镜生成',
  'shot-list-generation': '镜头清单生成',
  'batch-shoot-planning': '批量拍摄规划',
  'caption-and-title-generation': '标题与发布说明生成',
  'cover-copy-generation': '封面文案生成',
  'content-repurposing': '一稿多平台改写',
  'content-quality-review': '内容质量审核',
  'fact-check-and-source-review': '事实与来源核查',
  'metric-diagnosis': '指标诊断',
  'experiment-design': '实验设计',
  'experiment-evaluation': '实验复盘',
  'knowledge-extraction': '品牌事实抽取',
  'tiktok-short-video-creation': 'TikTok 短视频创作',
  'facebook-post-and-longform': 'Facebook 图文与长文创作',
  'youtube-shorts-and-long-video': 'YouTube Shorts 与长视频创作',
  'instagram-reels-carousel': 'Instagram Reels 与轮播创作',
  'reddit-community-post': 'Reddit 社区帖子创作',
  'linkedin-b2b-post': 'LinkedIn B2B 帖子创作',
  'xiaohongshu-note': '小红书笔记创作',
  'douyin-shipinhao-short-video': '抖音与视频号短视频创作',
  'website-seo-article': '官网 SEO 文章创作',
}

/** 内容形态 */
export const CONTENT_TYPE_LABELS: Record<string, string> = {
  short_video: '短视频',
  image_text: '图文',
  long_post: '长文',
}

/** 平台 */
export const PLATFORM_LABELS: Record<string, string> = {
  douyin: '抖音',
  xiaohongshu: '小红书',
  shipinhao: '视频号',
  wechat_channels: '视频号',
  wechat: '微信公众号',
  wechat_oa: '微信公众号',
  bilibili: 'B 站',
  offline: '线下',
  tiktok: 'TikTok',
  facebook: 'Facebook',
  youtube: 'YouTube',
  instagram: 'Instagram',
  reddit: 'Reddit',
  linkedin: 'LinkedIn',
  website: '独立站 / 网站',
  other: '其他',
}

export const DOMESTIC_PLATFORMS = [
  'douyin',
  'xiaohongshu',
  'shipinhao',
  'wechat_channels',
  'wechat',
  'wechat_oa',
  'bilibili',
  'offline',
] as const

export const FOREIGN_PLATFORMS = [
  'tiktok',
  'facebook',
  'youtube',
  'instagram',
  'reddit',
  'linkedin',
  'website',
  'other',
] as const

/** 工作区角色（用户可读名） */
export const ROLE_LABELS: Record<string, string> = {
  viewer: '只读',
  editor: '编辑',
  admin: '管理员',
  owner: '所有者',
}

/** 模型供应商 */
export const PROVIDER_LABELS: Record<string, string> = {
  anthropic: 'Anthropic（模型品牌）',
  openai_compatible: '兼容接口',
  mock: '演示模式',
  demo: '演示模式',
}

/** 任务生命周期事件 */
export const EVENT_LABELS: Record<string, string> = {
  'task.queued': '任务排队',
  'task.started': '开始执行',
  'task.succeeded': '执行成功',
  'task.failed': '执行失败',
  'task.cancelled': '已取消',
  'task.retry_scheduled': '安排重试',
  'task.artifact_persisted': '结果已保存',
  'task.validation_failed': '格式校验失败',
  'task.cancel_requested': '请求取消',
}

const pick = (map: Record<string, string>, key?: string | null) => (key ? (map[key] ?? key) : '—')

export const agentLabel = (key?: string | null) => pick(AGENT_LABELS, key)
export const taskTypeLabel = (key?: string | null) => pick(TASK_TYPE_LABELS, key)
export const taskStatusLabel = (key?: string | null) => pick(TASK_STATUS_LABELS, key)
export const artifactLabel = (key?: string | null) => pick(ARTIFACT_LABELS, key)
export const providerLabel = (key?: string | null) => pick(PROVIDER_LABELS, key)
export const eventLabel = (key?: string | null) => pick(EVENT_LABELS, key)
export const roleLabel = (key?: string | null) => pick(ROLE_LABELS, key)
export const contentTypeLabel = (key?: string | null) => pick(CONTENT_TYPE_LABELS, key)
export const platformLabel = (key?: string | null) => pick(PLATFORM_LABELS, key)
export const skillLabel = (key?: string | null) => pick(SKILL_LABELS, key)

/** 工作台常用：把 "agent / task_type" 合成一句中文 */
export function taskTitle(agentKey?: string | null, taskType?: string | null): string {
  const a = agentKey ? agentLabel(agentKey) : ''
  const t = taskType ? taskTypeLabel(taskType) : ''
  if (a && t && a !== t) return `${a} · ${t}`
  return t || a || '未命名任务'
}
