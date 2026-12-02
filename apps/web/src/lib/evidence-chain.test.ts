import { describe, expect, it } from 'vitest'
import type { AgentEvaluation } from './api-client'
import { comparableEvaluations, evidenceChainSummary } from './evidence-chain'

const row = (overrides: Partial<AgentEvaluation>): AgentEvaluation => ({
  id: 'e-1',
  agent_version_id: 'v-1',
  agent_key: 'script_writer',
  task_type: 'script_generate',
  suite_key: 'v1/script_generate',
  suite_sha256: 'suite-a',
  rubric_version: 'r1',
  runner: 'offline',
  provider: 'mock',
  model: 'mock-model',
  status: 'succeeded',
  case_count: 3,
  passed_count: 3,
  failed_count: 0,
  average_score: 100,
  error_message: null,
  started_at: null,
  finished_at: '2026-12-02T10:00:00Z',
  created_at: '2026-12-02T10:00:00Z',
  ...overrides,
})

describe('evidence chain helpers', () => {
  it('only treats successful evaluations under the same identity as comparable', () => {
    const baseline = row({})
    const candidates = [
      row({ id: 'e-2', agent_version_id: 'v-2' }),
      row({ id: 'e-3', agent_version_id: 'v-1' }),
      row({ id: 'e-4', agent_version_id: 'v-2', status: 'failed' }),
      row({ id: 'e-5', agent_version_id: 'v-2', suite_sha256: 'suite-b' }),
      row({ id: 'e-6', agent_version_id: 'v-2', provider: 'live' }),
    ]
    expect(comparableEvaluations(baseline, candidates).map((e) => e.id)).toEqual(['e-2'])
  })

  it('keeps the evidence boundary explicit when no comparison is possible', () => {
    expect(evidenceChainSummary(0)).toContain('没有可比较的跨版本证据')
    expect(evidenceChainSummary(1)).toContain('可查看 1 条同身份对照')
    expect(evidenceChainSummary(2)).toContain('证据，不是部署门禁')
  })
})
