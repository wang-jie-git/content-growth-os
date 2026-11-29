/** Topic Center types — mirrors apps/api/app/domains/topics/schemas.py */

export type TopicScoreKey = 'audience_fit' | 'strategy_fit' | 'hook_strength' | 'originality' | 'feasibility'

export type Topic = {
  id: string
  project_id: string
  pillar_id: string | null
  strategy_id: string | null
  title: string
  // Blueprint §7.9 field names. These used to be angle/hook/objective/talking_points
  // and the drift made TopicCard crash on .length of an undefined array.
  premise: string
  audience_pain: string
  content_goal: string
  format: string
  hook_idea: string
  key_points: string[]
  evidence_notes: unknown[]
  cta: string
  scores: Partial<Record<TopicScoreKey, number>>
  scores_override: Partial<Record<TopicScoreKey, number>>
  score_total: number
  score_rationale: string
  status: string
  source: string
  duplicate_of_id: string | null
  similarity: number | null
  task_id: string | null
  plan_id: string | null
  notes: string | null
  created_at: string
}

export type TopicBatch = {
  id: string
  project_id: string
  requested: number
  created_count: number
  duplicates_dropped: number
  research_mode: string
  summary: string | null
  plan_id: string | null
  created_at: string
}

export type Diversity = {
  ok: boolean
  warnings: string[]
  pillars: number
  formats: number
  duplicate_pairs: number
  hook_shapes?: Record<string, number>
  dominant_hook?: string
  dominant_ratio?: number
  batch_id?: string
  created_count?: number
}

export const SCORE_LABELS: Record<TopicScoreKey, string> = {
  audience_fit: '受众贴合',
  strategy_fit: '策略贴合',
  hook_strength: '钩子强度',
  originality: '原创度',
  feasibility: '可执行',
}

export const SCORE_DIMS: TopicScoreKey[] = ['audience_fit', 'strategy_fit', 'hook_strength', 'originality', 'feasibility']

export const FORMAT_LABELS: Record<string, string> = {
  short_video: '短视频',
  image_text: '图文',
  long_post: '长文',
}

export const STATUS_LABELS: Record<string, string> = {
  idea: '待定',
  researched: '已研究',
  selected: '已选中',
  converted: '已转内容',
  rejected: '已淘汰',
  archived: '已归档',
}

export const STATUS_TONE: Record<string, string> = {
  idea: 'queued',
  researched: 'running',
  selected: 'succeeded',
  converted: 'succeeded',
  rejected: 'cancelled',
  archived: 'cancelled',
}

export const HOOK_SHAPE_LABELS: Record<string, string> = {
  measure_closeup: '量尺/平铺特写',
  number_led: '数字开场',
  contrast: '对比',
  plain: '普通叙述',
}
