import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import type { LoopSummary, PlanDetail } from '../../lib/project-types'
import { PlanGraph } from './PlanGraph'

function detail(loop: LoopSummary | null): PlanDetail {
  return {
    plan: {
      id: 'p-1',
      project_id: 'project-1',
      workflow_key: 'script_revision_loop',
      workflow_template_id: null,
      workflow_template_sha256: null,
      title: '有界返修循环',
      objective: '审核脚本',
      status: 'paused',
      summary: null,
      conflicts: [],
      warnings: [],
      created_at: '2026-12-01T00:00:00Z',
      finished_at: null,
    },
    nodes: [],
    approvals: [],
    workflow_template: null,
    revision_suggestion: {
      eligible: Boolean(loop?.awaiting_decision),
      verdict: 'revise',
      rounds_used: 0,
      max_rounds: 1,
      next_round: loop?.awaiting_decision ? 1 : null,
      reason: '审核要求修改；需人工决定是否返修',
      content_id: 'c-1',
      content_status: 'draft',
      latest_revision_node: null,
      latest_revision_node_id: null,
      loop: loop ?? null,
    },
  }
}

function render(loop: LoopSummary | null) {
  return renderToStaticMarkup(
    <PlanGraph
      data={detail(loop)}
      onApprove={() => undefined}
      onResume={() => undefined}
      onRevision={() => undefined}
      onOpenStrategy={() => undefined}
      approving={false}
      resuming={false}
      revising={false}
      error={null}
    />,
  )
}

describe('PlanGraph bounded revision loop', () => {
  it('shows the human revision decision and the single-round boundary', () => {
    const html = render({
      enabled: true,
      stage: 'revision_decision',
      round: 0,
      max_rounds: 1,
      awaiting_decision: true,
      last_verdict: 'revise',
      stop_reason: null,
    })
    expect(html).toContain('等待人工决定')
    expect(html).toContain('批准本轮返修')
    expect(html).toContain('每轮返修都必须人工批准；复查后不会自动继续，也不会自动批准或发布。')
  })

  it('explains the one pre-approved round and stops at the human spot-check', () => {
    const html = render({
      enabled: true,
      stage: 'human_spot_check',
      round: 1,
      max_rounds: 1,
      awaiting_decision: false,
      last_verdict: 'revise',
      automatic_revision: true,
      stop_reason: null,
    })
    expect(html).toContain('自动返修已停止，等待人工抽查或人工决定')
    expect(html).toContain('计划批准时预授权最多 2 轮自动返修')
    expect(html).toContain('不会自动批准或发布')
    expect(html).not.toContain('批准本轮返修')
  })

  it('never exposes a revision action after the round is complete', () => {
    const html = render({
      enabled: true,
      stage: 'awaiting_next_cycle',
      round: 1,
      max_rounds: 1,
      awaiting_decision: false,
      last_verdict: 'revise',
      stop_reason: '本轮返修与复查已完成；继续返修需人工另建计划',
    })
    expect(html).not.toContain('批准本轮返修')
    expect(html).toContain('另建计划')
  })
})
