import type { AgentEvaluation } from './api-client'

/** Offline evidence is comparable only under identical suite and runner identity. */
export function comparableEvaluations(
  baseline: AgentEvaluation,
  candidates: AgentEvaluation[],
): AgentEvaluation[] {
  return candidates.filter((item) =>
    item.status === 'succeeded' &&
    item.id !== baseline.id &&
    item.agent_key === baseline.agent_key &&
    item.task_type === baseline.task_type &&
    item.suite_key === baseline.suite_key &&
    item.suite_sha256 === baseline.suite_sha256 &&
    item.rubric_version === baseline.rubric_version &&
    item.runner === baseline.runner &&
    item.provider === baseline.provider &&
    item.model === baseline.model &&
    item.agent_version_id !== baseline.agent_version_id,
  )
}

export function evidenceChainSummary(count: number): string {
  if (count <= 0) return '没有可比较的跨版本证据；同一版本重复运行不算新基线。'
  return `可查看 ${count} 条同身份对照；这是离线回归证据，不是部署门禁。`
}
