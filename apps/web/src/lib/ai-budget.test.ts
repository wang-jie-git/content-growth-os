import { describe, expect, it } from 'vitest'
import { budgetBody, budgetForm, budgetSummary, type AiBudget } from './ai-budget'

function sample(overrides: Partial<AiBudget> = {}): AiBudget {
  return {
    enabled: false,
    period_days: 30,
    max_tokens: null,
    max_cost_usd: null,
    can_edit: true,
    ...overrides,
  }
}

describe('workspace AI budget form', () => {
  it('maps blank optional budgets to null instead of zero', () => {
    expect(budgetBody(true, '', '', '')).toEqual({
      enabled: true,
      period_days: 30,
      max_tokens: null,
      max_cost_usd: null,
    })
  })

  it('maps server values back into editable strings', () => {
    expect(budgetForm(sample({ enabled: true, max_tokens: 4000, max_cost_usd: 1.5 }))).toEqual({
      enabled: true,
      periodDays: '30',
      maxTokens: '4000',
      maxCostUsd: '1.5',
    })
    expect(budgetForm(undefined).periodDays).toBe('30')
  })

  it('summarizes the configured limits', () => {
    expect(budgetSummary(sample())).toBe('未启用')
    expect(budgetSummary(sample({ enabled: true, max_tokens: 4000, max_cost_usd: 1.5 }))).toBe(
      '近 30 天 · 4000 tokens / $1.50',
    )
  })
})
