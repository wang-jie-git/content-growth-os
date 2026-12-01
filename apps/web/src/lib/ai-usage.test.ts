import { describe, expect, it } from 'vitest'
import { formatCost, formatLatency, type UsageSummary } from './ai-usage'

function summary(overrides: Partial<UsageSummary> = {}, total: Partial<UsageSummary['total']> = {}): UsageSummary {
  return {
    group_by: 'model',
    since: null,
    buckets: [],
    total: { calls: 0, prompt_tokens: 0, completion_tokens: 0, total_tokens: 0, cost_usd: 0, unpriced_calls: 0, ...total },
    priced_calls: 0,
    cost_complete: false,
    ...overrides,
  }
}

describe('usage display honesty', () => {
  it('shows a dash for no calls, not $0.00', () => {
    expect(formatCost(summary())).toBe('—')
  })

  it('labels unpriced calls instead of presenting zero cost as known', () => {
    expect(formatCost(summary({ priced_calls: 0 }, { calls: 3, unpriced_calls: 3 }))).toBe('未配置价格')
    expect(formatCost(summary({ priced_calls: 1 }, { calls: 3, cost_usd: 0.12, unpriced_calls: 2 }))).toContain('部分未计价')
  })

  it('formats complete priced totals and missing latency', () => {
    expect(formatCost(summary({ priced_calls: 2, cost_complete: true }, { calls: 2, cost_usd: 0.25 }))).toBe('$0.2500')
    expect(formatLatency(null)).toBe('—')
  })
})
