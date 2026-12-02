import { describe, expect, it } from 'vitest'
import type { AgentCard, AgentEvaluation, CitationSummary, FeedbackSummary, Page } from './api-client'
import type { UsageSummary } from './ai-usage'
import { buildAgentCoverage, coverageLabel, isSystemAgent } from './agent-coverage'

const agent = (key: string): AgentCard => ({
  agent_key: key,
  name: key,
  description: '',
  category: 'content',
  version: '1',
  task_types: ['script_generate'],
  artifact_type: 'script',
  allowed_tools: [],
  human_review_policy: 'manual',
  default_max_tokens: 1000,
  default_timeout_seconds: 60,
  enabled: true,
})

const evaluation = (key: string, status: 'succeeded' | 'failed', created: string): AgentEvaluation => ({
  id: `${key}-${created}`,
  agent_version_id: 'v1',
  agent_key: key,
  task_type: 'script_generate',
  suite_key: 'v1/script_generate',
  suite_sha256: 'suite',
  rubric_version: 'r1',
  runner: 'offline',
  provider: 'mock',
  model: 'mock',
  status,
  case_count: 1,
  passed_count: 1,
  failed_count: 0,
  average_score: 100,
  error_message: null,
  started_at: null,
  finished_at: created,
  created_at: created,
})

const usage: UsageSummary = {
  group_by: 'agent',
  since: '2026-11-02T00:00:00Z',
  buckets: [{ key: 'observed_agent', calls: 3, prompt_tokens: 30, completion_tokens: 20, total_tokens: 50, input_cost_usd: 0, output_cost_usd: 0, cost_usd: 0, unpriced_calls: 3, avg_latency_ms: 100 }],
  total: { calls: 3, prompt_tokens: 30, completion_tokens: 20, total_tokens: 50, cost_usd: 0, unpriced_calls: 3 },
  priced_calls: 0,
  cost_complete: false,
}

describe('agent coverage matrix', () => {
  it('separates offline calibration, observed evidence and registration only', () => {
    const agents: Page<AgentCard> = { items: [agent('calibrated_agent'), agent('observed_agent'), agent('quiet_agent')], total: 3, next_cursor: null }
    const evals: Page<AgentEvaluation> = { items: [evaluation('calibrated_agent', 'succeeded', '2026-12-01T00:00:00Z'), evaluation('calibrated_agent', 'failed', '2026-12-02T00:00:00Z')], total: 2, next_cursor: null }
    const feedback: FeedbackSummary = { items: [], total: 0, next_cursor: null }
    const citations: CitationSummary = { items: [], total: 0, next_cursor: null }
    const rows = buildAgentCoverage(agents, evals, feedback, citations, usage)
    expect(rows.map((row) => [row.agent.agent_key, row.evidenceLevel])).toEqual([
      ['calibrated_agent', 'calibrated'],
      ['observed_agent', 'observed'],
      ['quiet_agent', 'registered_only'],
    ])
    expect(rows[0].evaluationCount).toBe(1)
    expect(rows[0].lastEvaluationAt).toBe('2026-12-01T00:00:00Z')
    expect(coverageLabel('registered_only')).toBe('仅注册')
  })

  it('marks system keys without counting them as business roles', () => {
    expect(isSystemAgent('runtime_probe')).toBe(true)
    expect(isSystemAgent('workflow_h_intake')).toBe(true)
    expect(isSystemAgent('script_writer')).toBe(false)
  })
})
