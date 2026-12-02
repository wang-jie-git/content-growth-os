import { describe, expect, it } from 'vitest'
import {
  regressionGateBody,
  regressionGateStatusLabel,
  regressionGateSummary,
  type AiRegressionGate,
} from './ai-regression-gate'

function gate(overrides: Partial<AiRegressionGate> = {}): AiRegressionGate {
  return {
    enabled: true,
    agent_key: 'content_strategist',
    baseline_evaluation_id: '11111111-1111-4111-8111-111111111111',
    candidate_evaluation_id: '22222222-2222-4222-8222-222222222222',
    can_edit: true,
    baseline_version_id: null,
    candidate_version_id: null,
    last_status: 'regressed',
    last_reason: null,
    ...overrides,
  }
}

describe('workspace regression gate helpers', () => {
  it('exposes which evidence pair is enforced', () => {
    expect(regressionGateSummary(gate())).toBe('content_strategist · 发现退化 · 11111111 → 22222222')
  })

  it('normalizes blank IDs to null so the server does not receive empty UUIDs', () => {
    expect(regressionGateBody({
      enabled: true,
      agent_key: '  ',
      baseline_evaluation_id: '',
      candidate_evaluation_id: ' 22222222-2222-4222-8222-222222222222 ',
    })).toEqual({
      enabled: true,
      agent_key: null,
      baseline_evaluation_id: null,
      candidate_evaluation_id: '22222222-2222-4222-8222-222222222222',
    })
  })
  it('shows why a gate state is not comparable', () => {
    expect(regressionGateStatusLabel('invalid')).toBe('证据不可核实')
    expect(regressionGateSummary(gate({ last_status: 'invalid', last_reason: '证据不可核实：评测不在同一工作区' })))
      .toContain('证据不可核实：评测不在同一工作区')
  })

})
