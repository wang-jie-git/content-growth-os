import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, StatusPill, formatTime } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type AiTask } from '../../lib/api-client'
import { objectiveLabel, type ProjectDetail, type Strategy, type StrategyJson } from '../../lib/project-types'

type AuditReport = {
  verdict?: string
  scores?: Record<string, number>
  findings?: string[]
  blocking_issues?: string[]
  revision_priorities?: string[]
  strengths?: string[]
  summary?: string
}

const SLOTS: { key: keyof StrategyJson; label: string; kind: 'str' | 'list' }[] = [
  { key: 'goal', label: '目标', kind: 'str' },
  { key: 'audience', label: '受众', kind: 'str' },
  { key: 'positioning_angle', label: '切入点', kind: 'str' },
  { key: 'message', label: '核心信息', kind: 'str' },
  { key: 'formats', label: '主力格式', kind: 'list' },
  { key: 'cadence', label: '节奏', kind: 'str' },
  { key: 'success_metrics', label: '成功指标', kind: 'list' },
  { key: 'risks', label: '风险', kind: 'list' },
  { key: 'assumptions', label: '假设', kind: 'list' },
  { key: 'research_refs', label: '引用来源', kind: 'list' },
]

export function StrategyTab({
  ws,
  projectId,
  detail,
  strategies,
  selectedDraft,
  onChanged,
  onStartPlan,
}: {
  ws: string
  projectId: string
  detail: ProjectDetail
  strategies: Strategy[]
  selectedDraft: Strategy | null
  onChanged: () => void
  onStartPlan: () => void
}) {
  const qc = useQueryClient()
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const selected = useMemo(
    () => strategies.find((s) => s.id === selectedId) ?? selectedDraft ?? detail.current_strategy ?? strategies[0] ?? null,
    [strategies, selectedId, selectedDraft, detail.current_strategy],
  )
  const [draft, setDraft] = useState<StrategyJson | null>(null)
  const [dirty, setDirty] = useState(false)
  const [showOverride, setShowOverride] = useState(false)
  const [reason, setReason] = useState('')

  useEffect(() => {
    if (selected && !dirty) setDraft(selected.strategy_json)
  }, [selected?.id, dirty, selected])

  const audit = useQuery({
    queryKey: ['audit', ws, projectId, selected?.plan_id],
    queryFn: async () => {
      if (!selected?.plan_id) return null
      const plan = await request<{ nodes: { key: string; output_json: Record<string, unknown> | null }[] }>(
        `/api/v1/workspaces/${ws}/plans/${selected.plan_id}`,
      )
      return (plan.nodes.find((n) => n.key === 'review')?.output_json ?? null) as AuditReport | null
    },
    enabled: Boolean(selected?.plan_id),
  })

  const strategyTask = useQuery({
    queryKey: ['strategy-task', ws, selected?.task_id],
    queryFn: () => request<AiTask>(`/api/v1/workspaces/${ws}/ai-tasks/${selected!.task_id}`),
    enabled: Boolean(selected?.task_id),
  })

  const save = useMutation({
    mutationFn: () =>
      request<Strategy>(`/api/v1/workspaces/${ws}/projects/${projectId}/strategies/${selected!.id}`, {
        method: 'PATCH',
        body: { strategy_json: draft },
      }),
    onSuccess: () => {
      setDirty(false)
      onChanged()
    },
  })

  const approve = useMutation({
    mutationFn: (override?: string) =>
      request<Strategy>(`/api/v1/workspaces/${ws}/projects/${projectId}/strategies/${selected!.id}/approve`, {
        method: 'POST',
        body: { override_reason: override ?? null },
      }),
    onSuccess: () => {
      setShowOverride(false)
      setReason('')
      void qc.invalidateQueries()
      onChanged()
    },
  })

  if (!selected || !draft) {
    return (
      <Card className="p-8 text-center">
        <p className="font-display text-[17px] text-mist-100">还没有策略</p>
        <p className="mt-2 text-[13px] text-mist-300">通过执行计划让 Content Strategist 生成草稿；AI 产出必须你批准才会生效。</p>
        <Button className="mt-4" onClick={onStartPlan}>
          去执行计划
        </Button>
      </Card>
    )
  }

  const isDraft = selected.status === 'draft'
  const checks = selected.checks
  const canApprove = checks.ok

  return (
    <div className="grid gap-5 lg:grid-cols-[220px_1fr]">
      <aside className="space-y-2">
        <Card className="divide-y divide-ink-800">
          {strategies.map((s) => (
            <button
              key={s.id}
              onClick={() => {
                if (dirty && !confirm('当前修改未保存，切换版本会丢失。继续？')) return
                setDirty(false)
                setSelectedId(s.id)
              }}
              className={cx(
                'flex w-full items-center justify-between px-3 py-2 text-left text-[12.5px]',
                selected.id === s.id ? 'bg-ink-800/80 text-mist-100' : 'text-mist-300 hover:bg-ink-800/40',
              )}
            >
              <span>
                v{s.version} · {s.source === 'ai' ? 'AI' : '手工'}
              </span>
              <StatusPill
                status={s.status === 'approved' ? 'succeeded' : s.status === 'superseded' ? 'cancelled' : 'queued'}
                label={s.status === 'approved' ? '正式' : s.status === 'superseded' ? '已取代' : '草稿'}
              />
            </button>
          ))}
        </Card>
        {selected.task_id ? (
          <Link to={`/ai-team/tasks/${selected.task_id}`} className="block px-1 text-[11.5px] text-fg-muted hover:text-mist-300">
            本次生成任务追踪 →
          </Link>
        ) : null}
      </aside>

      <div className="space-y-4">
        <Card className="p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-[13px] text-mist-200">
              v{selected.version} · {formatTime(selected.created_at)}
              {dirty ? <span className="ml-2 text-gold-400">未保存</span> : null}
            </div>
            <div className="flex gap-2">
              {isDraft ? (
                <Button size="sm" variant="outline" disabled={!dirty} loading={save.isPending} onClick={() => save.mutate()}>
                  保存草稿
                </Button>
              ) : null}
              {isDraft ? (
                <Button
                  size="sm"
                  loading={approve.isPending}
                  onClick={() => {
                    if (!canApprove) {
                      setShowOverride(true)
                      return
                    }
                    if (confirm(`批准 v${selected.version} 为正式策略？它会成为该项目所有内容的上游基线。`)) approve.mutate(undefined)
                  }}
                >
                  批准为正式策略
                </Button>
              ) : null}
            </div>
          </div>

          {checks.blockers.length > 0 ? (
            <div className="mt-3 rounded-lg border border-ember-500/30 bg-ember-500/5 p-3 text-[12.5px] text-ember-400">
              <p className="font-medium">阻塞问题（批准前需解决，或填写理由强制批准）</p>
              <ul className="mt-1 space-y-1">
                {checks.blockers.map((b, i) => (
                  <li key={i}>· {b}</li>
                ))}
              </ul>
            </div>
          ) : null}
          {checks.warnings.length > 0 ? (
            <ul className="mt-3 space-y-1 text-[12px] text-gold-400">
              {checks.warnings.map((w, i) => (
                <li key={i}>⚠ {w}</li>
              ))}
            </ul>
          ) : null}
          {save.isError ? <p className="mt-2 text-[12px] text-ember-400">{(save.error as Error).message}</p> : null}
          {approve.isError ? <p className="mt-2 text-[12px] text-ember-400">{(approve.error as Error).message}</p> : null}

          {showOverride ? (
            <div className="mt-3 space-y-2 rounded-lg border border-ink-700 bg-ink-950/40 p-3">
              <p className="text-[12.5px] text-mist-200">强制批准需要填写理由（写入审计）。</p>
              <textarea
                className="w-full rounded border border-ink-600 bg-ink-950/60 px-2 py-1.5 text-[12.5px] text-mist-100"
                rows={2}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="例如：先跑两周验证，指标本周补上"
              />
              <div className="flex gap-2">
                <Button size="sm" disabled={!reason.trim()} loading={approve.isPending} onClick={() => approve.mutate(reason)}>
                  确认强制批准
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setShowOverride(false)}>
                  取消
                </Button>
              </div>
            </div>
          ) : null}
        </Card>

        {audit.data ? <AuditPanel report={audit.data} /> : null}

        <Card className="p-5">
          <h3 className="font-display text-[16px] text-mist-100">内容支柱</h3>
          <div className="mt-3 space-y-3">
            {draft.pillars.map((p, idx) => (
              <div key={p.key} className="rounded-lg border border-ink-700 p-3">
                <div className="flex items-baseline justify-between">
                  <input
                    readOnly={!isDraft}
                    className="w-full bg-transparent font-display text-[15px] text-mist-100 outline-none"
                    value={p.name}
                    onChange={(e) => {
                      const pillars = draft.pillars.map((x, i) => (i === idx ? { ...x, name: e.target.value } : x))
                      setDraft({ ...draft, pillars })
                      setDirty(true)
                    }}
                  />
                  <span className="ml-2 shrink-0 text-[10.5px] text-fg-muted" title={`支柱标识：${p.key}`}>
                    标识
                  </span>
                </div>
                <textarea
                  readOnly={!isDraft}
                  rows={2}
                  className="mt-1 w-full resize-y bg-transparent text-[12.5px] leading-relaxed text-mist-300 outline-none"
                  value={p.description}
                  onChange={(e) => {
                    const pillars = draft.pillars.map((x, i) => (i === idx ? { ...x, description: e.target.value } : x))
                    setDraft({ ...draft, pillars })
                    setDirty(true)
                  }}
                />
                <p className="mt-1 text-[11.5px] text-fg-muted">
                  目标：{objectiveLabel(p.objective, p.objective_code)}
                </p>
                {p.example_angles.length > 0 ? (
                  <ul className="mt-1 space-y-0.5 text-[11.5px] text-mist-300">
                    {p.example_angles.map((a, j) => (
                      <li key={j}>
                        · {a}
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <h3 className="font-display text-[16px] text-mist-100">其余字段</h3>
          <div className="mt-3 space-y-3">
            {SLOTS.map((slot) =>
              slot.key === 'success_metrics' || slot.key === 'risks' || slot.key === 'assumptions' || slot.key === 'research_refs' ? (
                <div key={slot.key}>
                  <p className="text-[12px] text-fg-muted">{slot.label}</p>
                  {((draft[slot.key] as string[]) ?? []).length ? (
                    <ul className="mt-1 space-y-0.5 text-[12.5px] text-mist-200">
                      {(draft[slot.key] as string[]).map((v, i) => (
                        <li key={i}>· {v}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-1 text-[12.5px] text-fg-muted">（空）</p>
                  )}
                </div>
              ) : slot.key === 'formats' ? (
                <p key={slot.key} className="text-[12.5px] text-mist-200">
                  <span className="text-fg-muted">{slot.label}：</span>
                  {(draft.formats ?? []).join(' / ')}
                </p>
              ) : (
                <p key={slot.key} className="text-[12.5px] leading-relaxed text-mist-200">
                  <span className="text-fg-muted">{slot.label}：</span>
                  {String(draft[slot.key] ?? '')}
                </p>
              ),
            )}
          </div>
        </Card>

        {selected.sources.length > 0 ? (
          <Card className="p-4">
            <h3 className="font-display text-[16px] text-mist-100">来源台账</h3>
            <p className="mt-1 text-[11.5px] text-fg-muted">
              这些是研究步骤真实检索到的页面（{selected.sources.length} 条）。标注「检索获取」的可以直接核对。
            </p>
            <ul className="mt-2 space-y-1 text-[12px]">
              {selected.sources.slice(0, 6).map((src) => (
                <li key={src.url} className="truncate">
                  <span className="mr-1 text-fg-faint">{src.origin === 'research_step' ? '●' : '○'}</span>
                  <a href={src.url} target="_blank" rel="noreferrer" className="text-mist-300 underline decoration-ink-600 hover:text-ember-400">
                    {src.url.length > 70 ? `${src.url.slice(0, 70)}…` : src.url}
                  </a>
                </li>
              ))}
            </ul>
          </Card>
        ) : (
          <p className="text-[12px] text-gold-400">本版本无外部来源：结论来自品牌资料与推断，请勿当作行业事实引用。</p>
        )}

        {strategyTask.data ? (
          <p className="text-[11.5px] text-fg-muted">
            生成：{strategyTask.data.model_name} · {strategyTask.data.duration_ms ? `${(strategyTask.data.duration_ms / 1000).toFixed(1)}s` : '—'} ·{' '}
            {strategyTask.data.prompt_tokens ?? 0}+{strategyTask.data.completion_tokens ?? 0} tokens
          </p>
        ) : null}
      </div>
    </div>
  )
}

function AuditPanel({ report }: { report: AuditReport }) {
  const verdictTone =
    report.verdict === 'pass' ? 'text-moss-400' : report.verdict === 'block' ? 'text-ember-400' : 'text-gold-400'
  return (
    <Card className="p-4">
      <div className="flex items-baseline justify-between">
        <h3 className="font-display text-[16px] text-mist-100">策略质检</h3>
        <span className={cx('text-[13px] font-medium', verdictTone)}>{report.verdict?.toUpperCase()}</span>
      </div>
      {report.scores ? (
        <div className="mt-2 flex flex-wrap gap-3 text-[12px] text-mist-300">
          {Object.entries(report.scores).map(([k, v]) => (
            <span key={k}>
              {SCORE_LABELS[k] ?? k} <span className="text-mist-100">{v}/5</span>
            </span>
          ))}
        </div>
      ) : null}
      {report.strengths?.length ? (
        <div className="mt-2 text-[12px] text-moss-400">
          {report.strengths.map((s, i) => (
            <p key={i}>✓ {s}</p>
          ))}
        </div>
      ) : null}
      {report.blocking_issues?.length ? (
        <div className="mt-2 text-[12px] text-ember-400">
          {report.blocking_issues.map((s, i) => (
            <p key={i}>✕ {s}</p>
          ))}
        </div>
      ) : null}
      {report.revision_priorities?.length ? (
        <div className="mt-2 text-[12px] text-mist-300">
          {report.revision_priorities.slice(0, 3).map((s, i) => (
            <p key={i}>→ {s}</p>
          ))}
        </div>
      ) : null}
      <p className="mt-2 text-[11px] text-fg-muted">质检只给建议，不能替你批准；最终决定权在你。</p>
    </Card>
  )
}

const SCORE_LABELS: Record<string, string> = {
  goal_clarity: '目标清晰',
  audience_relevance: '受众相关',
  pillar_distinction: '支柱区分',
  executability: '可执行',
  brand_consistency: '品牌一致',
  hook: '钩子',
}
