import { describe, expect, it } from 'vitest'
import { evalTrendLabel, evalTrendSegments, type EvalTrendPoint } from './agent-console'

function point(overrides: Partial<EvalTrendPoint>): EvalTrendPoint {
  return {
    evaluation_id: 'eval',
    agent_version_id: 'version',
    version_label: null,
    finished_at: '2026-12-01T10:00:00Z',
    created_at: '2026-12-01T10:00:00Z',
    passed_count: 1,
    failed_count: 0,
    case_count: 1,
    average_score: 1,
    ...overrides,
  }
}

describe('eval trend timeline', () => {
  it('links adjacent successful rows only when the immutable version changes', () => {
    const segments = evalTrendSegments([
      point({ evaluation_id: 'e1', agent_version_id: 'v1', finished_at: '2026-12-01T10:00:00Z' }),
      point({ evaluation_id: 'e2', agent_version_id: 'v1', finished_at: '2026-12-01T10:05:00Z' }),
      point({ evaluation_id: 'e3', agent_version_id: 'v2', finished_at: '2026-12-01T10:10:00Z' }),
    ])
    expect(segments).toEqual([{ baseline_id: 'e2', candidate_id: 'e3', status: 'unchanged' }])
  })

  it('labels a point by time and passed cases', () => {
    expect(evalTrendLabel(point({ passed_count: 3, case_count: 4 }))).toContain('3/4')
  })
})
