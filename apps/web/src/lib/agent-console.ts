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
