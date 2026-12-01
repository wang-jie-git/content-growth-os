/** Workspace AI usage summary shapes and honest display labels. */

export type UsageBucket = {
  key: string
  calls: number
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  input_cost_usd: number
  output_cost_usd: number
  cost_usd: number
  unpriced_calls: number
  avg_latency_ms: number | null
}

export type UsageSummary = {
  group_by: 'model' | 'agent'
  since: string | null
  buckets: UsageBucket[]
  total: { calls: number; prompt_tokens: number; completion_tokens: number; total_tokens: number; cost_usd: number; unpriced_calls: number }
  priced_calls: number
  cost_complete: boolean
}

export function formatCost(summary: UsageSummary): string {
  if (summary.total.calls === 0) return '—'
  if (summary.priced_calls === 0) return '未配置价格'
  if (!summary.cost_complete) return `$${summary.total.cost_usd.toFixed(4)}（部分未计价）`
  return `$${summary.total.cost_usd.toFixed(4)}`
}

export function formatLatency(ms: number | null): string {
  return ms === null ? '—' : `${Math.round(ms)}ms`
}
