import type { EvalSuite } from './api-client'

export type EvalSuiteGroup = {
  label: string
  suites: EvalSuite[]
}

const OFFLINE_SUITE_GROUPS: { label: string; taskTypes: string[] }[] = [
  {
    label: '核心内容生产',
    taskTypes: [
      'strategy_generate',
      'topic_generate',
      'script_generate',
      'script_variants',
      'production_plan',
      'content_repurpose',
    ],
  },
  {
    label: '洞察与证据边界',
    taskTypes: ['research_brief', 'audience_insight', 'community_insight', 'diagnosis'],
  },
  {
    label: '质量与发布边界',
    taskTypes: ['script_review', 'publishing_readiness', 'ai_quality_audit'],
  },
  { label: '编排与提案', taskTypes: ['content_director_proposal'] },
]

/**
 * Group suites for display only. The server remains the source of suite identity
 * and task type; grouping never changes the evaluation request body.
 */
export function groupEvalSuites(suites: EvalSuite[]): EvalSuiteGroup[] {
  const grouped: EvalSuiteGroup[] = []
  const groupedTaskTypes = new Set<string>()
  for (const group of OFFLINE_SUITE_GROUPS) {
    const members = suites.filter((suite) => group.taskTypes.includes(suite.task_type))
    if (!members.length) continue
    grouped.push({ label: group.label, suites: members })
    for (const taskType of group.taskTypes) groupedTaskTypes.add(taskType)
  }
  const other = suites.filter((suite) => !groupedTaskTypes.has(suite.task_type))
  if (other.length) grouped.push({ label: '其他离线套件', suites: other })
  return grouped
}

/** Forward only server-owned suite identity; never send hashes or version IDs. */
export function evaluationCreateBody(
  agentKey: string,
  suite: Pick<EvalSuite, 'key' | 'task_type'> | undefined,
) {
  if (!agentKey || !suite) throw new Error('请选择 Agent 和评测套件')
  return { agent_key: agentKey, task_type: suite.task_type, suite_key: suite.key }
}

export function evaluateAgentRun(agentKey: string, suite: EvalSuite | undefined) {
  if (!suite || !agentKey) return null
  return evaluationCreateBody(agentKey, suite)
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

export type EvalTrendPoint = {
  evaluation_id: string
  agent_version_id: string
  version_label: string | null
  finished_at: string | null
  created_at: string
  passed_count: number
  failed_count: number
  case_count: number
  average_score: number | null
}

export type EvalTrendSegment = {
  baseline_id: string
  candidate_id: string
  status: 'unchanged' | 'changed' | 'regressed'
}

/** Build adjacent cross-version comparison segments from already-loaded eval rows. */
export function evalTrendSegments(points: EvalTrendPoint[]): EvalTrendSegment[] {
  const comparable = [...points].sort(
    (a, b) => new Date(a.finished_at ?? a.created_at).getTime() - new Date(b.finished_at ?? b.created_at).getTime(),
  )
  return comparable.flatMap((candidate, index) => {
    const baseline = comparable[index - 1]
    if (!baseline || baseline.agent_version_id === candidate.agent_version_id) return []
    return [
      {
        baseline_id: baseline.evaluation_id,
        candidate_id: candidate.evaluation_id,
        status: 'unchanged',
      },
    ]
  })
}

export function evalTrendLabel(point: EvalTrendPoint): string {
  const time = point.finished_at ?? point.created_at
  return `${formatEvalTime(time)} · ${point.passed_count}/${point.case_count}`
}

function formatEvalTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
