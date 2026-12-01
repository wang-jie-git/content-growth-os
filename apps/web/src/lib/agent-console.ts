import type { EvalSuite } from './api-client'

/** The console never sends hashes or version IDs; the server owns them. */
export function evaluationCreateBody(agentKey: string, suiteKey: string) {
  const suite = suiteFor(suiteKey)
  if (!suite) throw new Error('请选择评测套件')
  return { agent_key: agentKey, task_type: suite.task_type, suite_key: suite.key }
}

function suiteFor(key: string): Pick<EvalSuite, 'key' | 'task_type'> | null {
  const known: Record<string, string> = { 'v1/strategy_generate': 'strategy_generate', 'v1/script_review': 'script_review' }
  return known[key] ? { key, task_type: known[key] } : null
}

export function evaluateAgentRun(agentKey: string, suite: EvalSuite | undefined) {
  if (!suite || !agentKey) return null
  return evaluationCreateBody(agentKey, suite.key)
}

const REGRESSION_CASE_LABELS: Record<string, string> = {
  unchanged: '无变化',
  improved: '改善',
  regressed: '退化',
  added: '新增用例',
  removed: '移除用例',
}

export function regressionStatusLabel(status: string): string {
  return ({ unchanged: '无变化', changed: '有变化', regressed: '发现退化' } as Record<string, string>)[status] ?? '未知'
}

export function regressionCaseStatusLabel(status: string): string {
  return REGRESSION_CASE_LABELS[status] ?? '未知'
}

export function regressionSummaryText(comparison: {
  status: string
  cases: { status: string }[]
}): string {
  const regressed = comparison.cases.filter((c) => c.status === 'regressed').length
  if (comparison.status === 'regressed') return `${regressed} 个用例出现检查项退化；这是证据，不是部署门禁`
  if (comparison.status === 'changed') return '未发现检查项退化，但存在改善或用例变化；这是证据，不是部署门禁'
  return '同一固定套件下未发现用例或检查项差异；这是证据，不是部署门禁'
}
