import type { AgentCard, AgentEvaluation, CitationSummary, FeedbackSummary, Page } from './api-client'
import type { UsageSummary } from './ai-usage'

export type AgentCoverageRow = {
  agent: AgentCard
  evaluationCount: number
  lastEvaluationAt: string | null
  feedbackCount: number
  citationCount: number
  usageCalls: number
  evidenceLevel: 'calibrated' | 'observed' | 'registered_only'
}

const SYSTEM_KEYS = new Set(['runtime_probe', 'workflow_h_intake'])

function addFeedbackCount(map: Map<string, number>, summary: FeedbackSummary | undefined): void {
  for (const group of summary?.items ?? []) {
    map.set(group.agent_key, (map.get(group.agent_key) ?? 0) + group.total)
  }
}

function addCitationCount(map: Map<string, number>, summary: CitationSummary | undefined): void {
  for (const group of summary?.items ?? []) {
    map.set(group.agent_key, (map.get(group.agent_key) ?? 0) + group.total)
  }
}

export function buildAgentCoverage(
  agents: Page<AgentCard> | undefined,
  evaluations: Page<AgentEvaluation> | undefined,
  feedback: FeedbackSummary | undefined,
  citations: CitationSummary | undefined,
  usage: UsageSummary | undefined,
): AgentCoverageRow[] {
  const evalCounts = new Map<string, { count: number; lastAt: string | null }>()
  for (const item of evaluations?.items ?? []) {
    if (item.status !== 'succeeded') continue
    const previous = evalCounts.get(item.agent_key) ?? { count: 0, lastAt: null }
    const time = item.finished_at ?? item.created_at
    evalCounts.set(item.agent_key, {
      count: previous.count + 1,
      lastAt: previous.lastAt && previous.lastAt > time ? previous.lastAt : time,
    })
  }

  const feedbackCounts = new Map<string, number>()
  addFeedbackCount(feedbackCounts, feedback)
  const citationCounts = new Map<string, number>()
  addCitationCount(citationCounts, citations)

  const usageCalls = new Map<string, number>()
  if (usage?.group_by === 'agent') {
    for (const bucket of usage.buckets) usageCalls.set(bucket.key, bucket.calls)
  }

  return (agents?.items ?? []).map((agent) => {
    const evalInfo = evalCounts.get(agent.agent_key)
    const feedbackCount = feedbackCounts.get(agent.agent_key) ?? 0
    const citationCount = citationCounts.get(agent.agent_key) ?? 0
    const calls = usageCalls.get(agent.agent_key) ?? 0
    const hasRealEvidence = calls > 0
    const hasOfflineEvidence = Boolean(evalInfo)
    const evidenceLevel: AgentCoverageRow['evidenceLevel'] =
      hasOfflineEvidence ? 'calibrated' : hasRealEvidence || feedbackCount > 0 || citationCount > 0 ? 'observed' : 'registered_only'
    return {
      agent,
      evaluationCount: evalInfo?.count ?? 0,
      lastEvaluationAt: evalInfo?.lastAt ?? null,
      feedbackCount,
      citationCount,
      usageCalls: calls,
      evidenceLevel,
    }
  })
}

export function isSystemAgent(agentKey: string): boolean {
  return SYSTEM_KEYS.has(agentKey)
}

export function coverageLabel(level: AgentCoverageRow['evidenceLevel']): string {
  if (level === 'calibrated') return '离线基线'
  if (level === 'observed') return '有观察证据'
  return '仅注册'
}

export function coverageHint(level: AgentCoverageRow['evidenceLevel']): string {
  if (level === 'calibrated') return '有成功离线评测；不代表 live-model 质量'
  if (level === 'observed') return '有真实用量或人工反馈；未形成离线基线'
  return '尚无评测、反馈或近 30 天真实用量'
}
