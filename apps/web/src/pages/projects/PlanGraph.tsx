import { Link } from 'react-router-dom'
import { Button, Card, StatusPill, formatTime } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import type { PlanDetail, PlanNode } from '../../lib/project-types'
import { ResearchPanel } from './ResearchPanel'
import { agentLabel } from '../../lib/labels'
import { workflowLabel } from './PlanPicker'

const PLAN_STATUS: Record<string, { tone: string; label: string }> = {
  awaiting_approval: { tone: 'queued', label: '待你批准' },
  running: { tone: 'running', label: '执行中' },
  paused: { tone: 'queued', label: '等待人工决定' },
  succeeded: { tone: 'succeeded', label: '已完成' },
  failed: { tone: 'failed', label: '有步骤失败' },
  cancelled: { tone: 'cancelled', label: '已取消' },
  planning: { tone: 'queued', label: '规划中' },
}

const NODE_STATUS: Record<string, { tone: string; label: string }> = {
  pending: { tone: 'queued', label: '等待' },
  queued: { tone: 'queued', label: '已排队' },
  running: { tone: 'running', label: '执行中' },
  succeeded: { tone: 'succeeded', label: '成功' },
  failed: { tone: 'failed', label: '失败' },
  skipped: { tone: 'cancelled', label: '已跳过' },
  cancelled: { tone: 'cancelled', label: '已取消' },
  waiting_human: { tone: 'running', label: '等待你决定' },
}

const LOOP_STAGE: Record<string, string> = {
  initial_review: '首轮审核执行中',
  revision_decision: '审核要求修改，等待你决定是否返修',
  revision: '返修草稿生成中',
  re_review: '复查返修稿中',
  human_spot_check: '自动返修已停止，等待人工抽查或人工决定',
  awaiting_next_cycle: '本轮已完成，继续返修需人工另建计划',
  stopped: '本循环已停止',
  cancelled: '本循环已取消',
  failed: '本循环有步骤失败',
}

export function PlanGraph({
  data,
  onApprove,
  onResume,
  onRevision,
  approving,
  resuming,
  revising,
  error,
  onOpenStrategy,
}: {
  data: PlanDetail
  onApprove: () => void
  onResume: () => void
  onRevision: (note: string | null) => void
  approving: boolean
  resuming: boolean
  revising: boolean
  error: Error | null
  onOpenStrategy: () => void
}) {
  const { plan, nodes, workflow_template: template, revision_suggestion: revision } = data
  const st = PLAN_STATUS[plan.status] ?? { tone: 'queued', label: plan.status }
  const loop = revision?.loop ?? null

  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="font-display text-[17px] text-mist-100">{plan.title}</h3>
            <StatusPill status={st.tone} label={st.label} />
          </div>
          {/* objective 里带着 "内容ID：<uuid>"，那是后端定位内容用的标记，
              对使用者是噪音。显示时剥掉，只留人读的那句。 */}
          <p className="mt-1 text-[12.5px] text-mist-300">
            {(plan.objective ?? '').replace(/内容ID[:：]\s*[0-9a-f-]{36}\s*/i, '').trim()}
          </p>
          <p className="mt-0.5 text-[11.5px] text-fg-muted">
            {workflowLabel(plan.workflow_key) || '计划'} · 创建 {formatTime(plan.created_at)}
            {plan.finished_at ? ` · 结束 ${formatTime(plan.finished_at)}` : ''}
          </p>
          {template ? (
            <p className="mt-0.5 font-mono text-[10.5px] text-fg-muted" title={template.content_sha256}>
              模板 v{template.version} · SHA {template.content_sha256.slice(0, 12)}
            </p>
          ) : null}
        </div>
        <div className="flex gap-2">
          {plan.status === 'awaiting_approval' ? (
            <Button size="sm" onClick={onApprove} loading={approving}>
              批准并执行
            </Button>
          ) : null}
          {plan.status === 'failed' || plan.status === 'running' ? (
            <Button size="sm" variant="outline" onClick={onResume} loading={resuming}>
              继续执行未完成步骤
            </Button>
          ) : null}
          {revision?.eligible ? (
            <Button
              size="sm"
              variant="outline"
              loading={revising}
              onClick={() => {
                const note = window.prompt(
                  loop
                    ? `批准按审核意见返修（第 ${loop.round + 1} / ${loop.max_rounds} 轮，仅此一轮）\n可填写给写手的备注：`
                    : `按审核意见返修（第 ${revision.rounds_used + 1} / ${revision.max_rounds} 轮）\n可填写给写手的备注：`,
                )
                if (note !== null) onRevision(note.trim() || null)
              }}
            >
              {loop ? '批准本轮返修' : '按审核意见返修'}
            </Button>
          ) : null}
          {plan.status === 'succeeded' ? (
            <Button size="sm" variant="outline" onClick={onOpenStrategy}>
              查看策略
            </Button>
          ) : null}
        </div>
      </div>

      {plan.status === 'awaiting_approval' ? (
        <p className="mt-3 rounded-lg border border-gold-400/25 bg-gold-400/5 p-3 text-[12.5px] text-gold-400">
          计划批准前不会调用任何模型。批准后按依赖顺序执行，每一步都是一个可在任务中心追踪的 AI 任务。
        </p>
      ) : null}
      {loop ? (
        <div
          className={`mt-3 rounded-lg border p-3 text-[12px] ${
            loop.awaiting_decision ? 'border-gold-400/25 bg-gold-400/5 text-gold-400' : 'border-ink-700 text-mist-300'
          }`}
        >
          <p className="font-medium">
            {loop.awaiting_decision ? '需要你决定：' : ''}
            {LOOP_STAGE[loop.stage] ?? loop.stage}
            {' · '}第 {loop.round} / {loop.max_rounds} 轮
            {loop.last_verdict ? ` · 最近结论 ${loop.last_verdict}` : ''}
          </p>
          <p className="mt-1 text-[11.5px]">
            {loop.automatic_revision
              ? '计划批准时预授权最多 2 轮自动返修；仅在复查仍要求修改时继续，达到上限或预算闸门拦截即停，不会自动批准或发布。'
              : '每轮返修都必须人工批准；复查后不会自动继续，也不会自动批准或发布。'}
            {loop.stop_reason ? ` ${loop.stop_reason}` : ''}
          </p>
        </div>
      ) : null}
      {revision && !revision.eligible && revision.verdict === 'revise' ? (
        <p className="mt-3 rounded-lg border border-ink-700 p-3 text-[12px] text-mist-300">
          当前不能返修：{revision.reason}
          {revision.rounds_used > 0 ? `（已用 ${revision.rounds_used} / ${revision.max_rounds} 轮）` : ''}
        </p>
      ) : null}
      {error ? <p className="mt-2 text-[12px] text-ember-400">{error.message}</p> : null}

      <ol className="mt-4 space-y-2">
        {nodes.map((n, idx) => (
          <li key={n.id}>
            <NodeRow node={n} index={idx} />
          </li>
        ))}
      </ol>

      {plan.conflicts.length > 0 ? (
        <div className="mt-3 rounded-lg border border-ink-700 p-3 text-[12px] text-mist-300">
          <p className="text-fg-muted">计划备注</p>
          {plan.conflicts.map((c, i) => (
            <p key={i} className="mt-1">
              · {c.step ? `[${c.step}] ` : ''}
              {c.reason ?? c.type}
            </p>
          ))}
        </div>
      ) : null}
    </Card>
  )
}

function NodeRow({ node, index }: { node: PlanNode; index: number }) {
  const st = NODE_STATUS[node.status] ?? { tone: 'queued', label: node.status }
  const summary = node.output_json
    ? String((node.output_json as { summary?: string }).summary ?? node.output_json.verdict ?? '')
    : ''
  return (
    <div
      className={cx(
        'rounded-lg border px-3 py-2.5',
        node.status === 'failed' ? 'border-ember-500/30 bg-ember-500/5' : 'border-ink-700 bg-ink-900/40',
      )}
    >
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-[13px]">
          <span className="font-mono text-[11px] text-fg-muted">{String(index + 1).padStart(2, '0')}</span>
          <span className="text-mist-100">{node.label}</span>
          <span className="text-[11px] text-fg-muted" title={node.agent_key}>{agentLabel(node.agent_key)}</span>
        </div>
        <div className="flex items-center gap-2">
          <StatusPill status={st.tone} label={st.label} />
          {node.task_id ? (
            <Link to={`/ai-team/tasks/${node.task_id}`} className="text-[11.5px] text-ember-400 hover:underline">
              追踪
            </Link>
          ) : null}
        </div>
      </div>
      {node.depends_on.length ? (
        <p className="mt-1 text-[11px] text-fg-muted">依赖：{node.depends_on.join(', ')}</p>
      ) : null}
      {node.skipped_reason ? <p className="mt-1 text-[12px] text-gold-400">跳过原因：{node.skipped_reason}</p> : null}
      {node.error_message ? <p className="mt-1 text-[12px] text-ember-400">失败：{node.error_message}</p> : null}
      {node.key === 'research' && node.output_json ? <ResearchPanel node={node} /> : null}
      {summary && node.key !== 'research' ? <p className="mt-1 line-clamp-2 text-[12px] text-mist-300">{summary}</p> : null}
    </div>
  )
}
