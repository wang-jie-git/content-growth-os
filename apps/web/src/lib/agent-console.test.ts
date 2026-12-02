import { describe, expect, it } from 'vitest'
import type { EvalSuite } from './api-client'
import { evalTrendLabel, evalTrendSegments, evaluationCreateBody, groupEvalSuites, type EvalTrendPoint } from './agent-console'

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


describe('evaluation create body', () => {
  it('forwards every server-listed suite without a hardcoded key map', () => {
    const suites = [
      { key: 'v1/strategy_generate', task_type: 'strategy_generate' },
      { key: 'v1/script_review', task_type: 'script_review' },
      { key: 'v1/script_generate', task_type: 'script_generate' },
      { key: 'v1/topic_generate', task_type: 'topic_generate' },
      { key: 'v1/production_plan', task_type: 'production_plan' },
      { key: 'v1/growth_review', task_type: 'growth_review' },
      { key: 'v1/content_repurpose', task_type: 'content_repurpose' },
      { key: 'v1/script_variants', task_type: 'script_variants' },
      { key: 'v1/content_director_proposal', task_type: 'content_director_proposal' },
      { key: 'v1/community_insight', task_type: 'community_insight' },
      { key: 'v1/publishing_readiness', task_type: 'publishing_readiness' },
      { key: 'v1/audience_insight', task_type: 'audience_insight' },
      { key: 'v1/research_brief', task_type: 'research_brief' },
      { key: 'v1/diagnosis', task_type: 'diagnosis' },
      { key: 'v1/knowledge_extraction', task_type: 'knowledge_extraction' },
      { key: 'v1/ai_quality_audit', task_type: 'ai_quality_audit' },
    ]
    for (const suite of suites) {
      expect(evaluationCreateBody('test_agent', suite)).toEqual({
        agent_key: 'test_agent',
        task_type: suite.task_type,
        suite_key: suite.key,
      })
    }
  })

  it('does not guess a task type when the suite is missing', () => {
    expect(() => evaluationCreateBody('test_agent', undefined)).toThrow('请选择 Agent 和评测套件')
  })
})


describe('evaluation suite grouping', () => {
  const suite = (key: string, task_type: string): EvalSuite => ({
    key,
    task_type,
    rubric_version: 'deterministic-schema-v1',
  })

  it('groups server-listed suites for display without changing their identity', () => {
    const groups = groupEvalSuites([
      suite('v1/script_generate', 'script_generate'),
      suite('v1/diagnosis', 'diagnosis'),
      suite('v1/ai_quality_audit', 'ai_quality_audit'),
    ])
    expect(groups.map((group) => group.label)).toEqual(['核心内容生产', '洞察与证据边界', '质量与发布边界'])
    expect(groups[0].suites[0]).toEqual(suite('v1/script_generate', 'script_generate'))
    expect(groups[1].suites[0]).toEqual(suite('v1/diagnosis', 'diagnosis'))
    expect(groups[2].suites[0]).toEqual(suite('v1/ai_quality_audit', 'ai_quality_audit'))
  })

  it('puts unknown suites in an other group instead of dropping them', () => {
    expect(groupEvalSuites([suite('v1/new_task', 'new_task')])).toEqual([
      { label: '其他离线套件', suites: [suite('v1/new_task', 'new_task')] },
    ])
  })
})
