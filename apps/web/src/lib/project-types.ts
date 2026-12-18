/** Project / strategy / plan types — mirrors apps/api/app/domains/projects/schemas.py */

export type Project = {
  id: string
  brand_id: string
  name: string
  description: string | null
  objective: string
  primary_platform: string
  market: string | null
  locale: string | null
  buyer_type: string | null
  target_audience: Record<string, unknown>
  start_date: string | null
  end_date: string | null
  cadence: Record<string, unknown>
  success_metrics: string[]
  status: string
  created_at: string
}

export type StrategyPillar = {
  key: string
  name: string
  description: string
  objective: string
  objective_code?: string
  target_audience: string
  formats: string[]
  example_angles: string[]
}

export type StrategyJson = {
  goal: string
  audience: string
  positioning_angle: string
  message: string
  pillars: StrategyPillar[]
  formats: string[]
  cadence: string
  success_metrics: string[]
  risks: string[]
  assumptions: string[]
  research_refs: string[]
  approval_override?: string
}

export type StrategyChecks = {
  ok: boolean
  blockers: string[]
  warnings: string[]
  pillar_count: number
}

export type Strategy = {
  id: string
  project_id: string
  version: number
  strategy_json: StrategyJson
  summary: string | null
  checks: StrategyChecks
  sources: { url: string; origin?: string; title?: string; relevance?: number }[]
  status: 'draft' | 'approved' | 'superseded'
  source: 'manual' | 'ai'
  task_id: string | null
  plan_id: string | null
  created_at: string
  approved_at: string | null
}

export type Pillar = {
  id: string
  key: string
  name: string
  description: string
  objective: string
  objective_code: string
  target_audience: string
  formats: string[]
  priority: number
  status: string
}

export type ProjectDetail = {
  project: Project
  brand_name: string
  brand_dna_version: number | null
  current_strategy: Strategy | null
  latest_strategy: Strategy | null
  strategies_count: number
  pillars_count: number
}

export type PlanNode = {
  id: string
  key: string
  label: string
  agent_key: string
  task_type: string
  depends_on: string[]
  status: string
  task_id: string | null
  error_message: string | null
  skipped_reason: string | null
  output_json: Record<string, unknown> | null
}

export type Plan = {
  id: string
  project_id: string | null
  workflow_key: string
  workflow_template_id: string | null
  workflow_template_sha256: string | null
  title: string
  objective: string
  status: string
  summary: string | null
  conflicts: { type?: string; step?: string; reason?: string }[]
  warnings: string[]
  created_at: string
  finished_at: string | null
}

export type Approval = {
  id: string
  plan_id: string | null
  approval_type: string
  title: string
  detail: Record<string, unknown>
  status: string
  note: string | null
  decided_at: string | null
  created_at: string
}

export type WorkflowTemplate = {
  id: string
  workflow_key: string
  version: number
  content_sha256: string
  source: string
}

export type LoopSummary = {
  enabled: boolean
  stage: string
  round: number
  max_rounds: number
  awaiting_decision: boolean
  last_verdict: string | null
  automatic_revision?: boolean
  stop_reason: string | null
}

export type RevisionSuggestion = {
  eligible: boolean
  verdict: string
  rounds_used: number
  max_rounds: number
  next_round: number | null
  reason: string
  content_id: string | null
  content_status: string | null
  latest_revision_node: string | null
  latest_revision_node_id: string | null
  loop: LoopSummary | null
}

export type PlanDetail = {
  plan: Plan
  nodes: PlanNode[]
  approvals: Approval[]
  workflow_template: WorkflowTemplate | null
  revision_suggestion: RevisionSuggestion | null
}

export const PLATFORM_LABELS: Record<string, string> = {
  xiaohongshu: '小红书',
  douyin: '抖音',
  shipinhao: '视频号',
  bilibili: 'B站',
  wechat_oa: '公众号',
  weibo: '微博',
  tiktok: 'TikTok',
  facebook: 'Facebook',
  youtube: 'YouTube',
  instagram: 'Instagram',
  reddit: 'Reddit',
  linkedin: 'LinkedIn',
  website: '独立站 / 网站',
  other: '其他',
}

export const MARKET_LABELS: Record<string, string> = {
  domestic: '内贸 / 国内',
  asia: '亚洲',
  africa: '非洲',
  latam: '拉丁美洲',
  middle_east: '中东',
  global: '全球',
}

export const BUYER_TYPE_LABELS: Record<string, string> = {
  b2b_importer: 'B2B 进口商',
  distributor: '经销商',
  retailer: '零售商',
  end_consumer: '终端消费者',
  other: '其他',
}

export const OBJECTIVE_LABELS: Record<string, string> = {
  awareness: '认知',
  engagement: '互动',
  leads: '线索',
  sales: '销售',
  education: '教育',
  community: '社群',
  other: '其他',
}

/**
 * 目标字段的历史数据有两种：稳定英文 code（awareness）和模型写的中文短语
 * （建立信任）。界面只做显示层翻译，不改数据库和 API 契约。
 */
export function objectiveLabel(value?: string | null, code?: string | null): string {
  const text = String(value ?? '').trim()
  const normalizedCode = String(code ?? '').trim().toLowerCase()
  if (!text) return OBJECTIVE_LABELS[normalizedCode] ?? '—'
  const direct = OBJECTIVE_LABELS[text.toLowerCase()]
  if (direct) return direct
  if (/[\u4e00-\u9fff]/.test(text)) return text
  if (normalizedCode && OBJECTIVE_LABELS[normalizedCode]) return OBJECTIVE_LABELS[normalizedCode]
  return text
}

export const PROJECT_STATUS_LABELS: Record<string, string> = {
  planning: '规划中',
  active: '进行中',
  paused: '已暂停',
  completed: '已完成',
  archived: '已归档',
}
