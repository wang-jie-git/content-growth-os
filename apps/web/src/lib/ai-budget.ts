/** Workspace AI budget gate shapes and pure form mapping. */

export type AiBudget = {
  enabled: boolean
  period_days: number
  max_tokens: number | null
  max_cost_usd: number | null
  can_edit: boolean
}

export type AiBudgetBody = {
  enabled: boolean
  period_days: number
  max_tokens: number | null
  max_cost_usd: number | null
}

/** Blank optional fields mean "no budget on this dimension", not zero. */
export function budgetBody(
  enabled: boolean,
  periodDays: string,
  maxTokens: string,
  maxCostUsd: string,
): AiBudgetBody {
  return {
    enabled,
    period_days: periodDays.trim() === '' ? 30 : Number(periodDays),
    max_tokens: maxTokens.trim() === '' ? null : Number(maxTokens),
    max_cost_usd: maxCostUsd.trim() === '' ? null : Number(maxCostUsd),
  }
}

export function budgetForm(budget: AiBudget | undefined): {
  enabled: boolean
  periodDays: string
  maxTokens: string
  maxCostUsd: string
} {
  if (!budget) {
    return { enabled: false, periodDays: '30', maxTokens: '', maxCostUsd: '' }
  }
  return {
    enabled: budget.enabled,
    periodDays: String(budget.period_days),
    maxTokens: budget.max_tokens === null ? '' : String(budget.max_tokens),
    maxCostUsd: budget.max_cost_usd === null ? '' : String(budget.max_cost_usd),
  }
}

export function budgetSummary(budget: AiBudget | undefined): string {
  if (!budget || !budget.enabled) return '未启用'
  const limits: string[] = []
  if (budget.max_tokens !== null) limits.push(`${budget.max_tokens} tokens`)
  if (budget.max_cost_usd !== null) limits.push(`$${budget.max_cost_usd.toFixed(2)}`)
  return `近 ${budget.period_days} 天 · ${limits.join(' / ') || '未配置限额'}`
}
