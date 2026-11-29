/** Phase 8 types — mirrors apps/api/app/domains/insights/schemas.py */

export type Sufficiency = {
  level: 'none' | 'insufficient' | 'weak' | 'ok'
  note: string
  total_views: number
  posts: number
  days: number
  may_conclude: boolean
  may_attribute: boolean
}

export type MetricPoint = {
  date: string | null
  platform: string
  views: number | null
  likes: number | null
  comments: number | null
  shares: number | null
  followers_gained: number | null
  completion_rate: number | null
  avg_watch_seconds: number | null
  raw: { posts?: number | null } | null
}

export type Analytics = {
  series: MetricPoint[]
  totals: { views: number; likes: number; comments: number; shares: number; followers_gained: number }
  sufficiency: Sufficiency
  metric_ids: string[]
}

export type InsightItem = { statement: string; metric?: string; value?: string; test?: string; confidence?: string }
export type Recommendation = { action: string; reason: string; evidence: string[] }

export type Insight = {
  id: string
  project_id: string | null
  insight_type: string
  title: string
  facts: InsightItem[]
  hypotheses: InsightItem[]
  recommendations: Recommendation[]
  confidence: string
  source_metrics_ids: string[]
  status: string
  created_at: string
}

export type ImportPreview = {
  kind: string
  row_count: number
  rows: { metric_date: string | null; values: Record<string, unknown>; raw: Record<string, unknown>; issues: string[] }[]
  anomalies: string[]
  sufficiency: Sufficiency
  requires_confirmation: boolean
}

export const SUFFICIENCY_LABEL: Record<string, { label: string; tone: string; hint: string }> = {
  none: { label: '无数据', tone: 'text-ember-400', hint: '没有任何播放数据，无法得出结论' },
  insufficient: { label: '样本不足', tone: 'text-ember-400', hint: '只能描述事实，不能做趋势或归因' },
  weak: { label: '样本偏少', tone: 'text-gold-400', hint: '可做方向性观察，不能下结论' },
  ok: { label: '数据足够', tone: 'text-moss-400', hint: '可以做对比与归因' },
}

export const INSIGHT_STATUS_LABELS: Record<string, string> = {
  new: '待处理',
  accepted: '已采纳',
  dismissed: '已忽略',
  applied: '已落地',
}
