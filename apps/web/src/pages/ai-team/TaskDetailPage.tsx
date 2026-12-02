import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { Button, Card, ErrorState, Skeleton, StatusPill, formatTime } from '../../components/ui/primitives'
import { request, type AiTask, type CitationDecision, type CitationFeedback, type Page, type TaskEvent, type TaskRun } from '../../lib/api-client'
import { useAuth, useWorkspaceId } from '../../lib/auth'
import { OutputSummary, RawJson } from './OutputSummary'
import { contextSectionLabel, eventLabel, taskTitle } from '../../lib/labels'
import { MemoryCitations } from './MemoryCitations'
import { parseMemoryCitation } from './memory-citations'

export function TaskDetailPage() {
  const { taskId } = useParams<{ taskId: string }>()
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const { workspace } = useAuth()

  const task = useQuery({
    queryKey: ['task', ws, taskId],
    queryFn: () => request<AiTask>(`/api/v1/workspaces/${ws}/ai-tasks/${taskId}`),
    refetchInterval: (q) => (q.state.data && ['queued', 'running'].includes(q.state.data.status) ? 1500 : false),
  })
  const runs = useQuery({ queryKey: ['runs', ws, taskId], queryFn: () => request<Page<TaskRun>>(`/api/v1/workspaces/${ws}/ai-tasks/${taskId}/runs`) })
  const events = useQuery({
    queryKey: ['events', ws, taskId],
    queryFn: () => request<Page<TaskEvent>>(`/api/v1/workspaces/${ws}/ai-tasks/${taskId}/events`),
  })
  const citationFeedback = useQuery({
    queryKey: ['task-citation-feedback', ws, taskId],
    queryFn: () => request<CitationFeedback[]>(`/api/v1/workspaces/${ws}/ai-tasks/${taskId}/citation-feedback`),
  })

  const retry = useMutation({
    mutationFn: () => request(`/api/v1/workspaces/${ws}/ai-tasks/${taskId}/retry`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['task', ws, taskId] })
      void qc.invalidateQueries({ queryKey: ['runs', ws, taskId] })
      void qc.invalidateQueries({ queryKey: ['events', ws, taskId] })
    },
  })
  const cancel = useMutation({
    mutationFn: () => request(`/api/v1/workspaces/${ws}/ai-tasks/${taskId}/cancel`, { method: 'POST' }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['task', ws, taskId] }),
  })

  if (task.isLoading) return <div className="mx-auto max-w-5xl px-8 py-10"><Skeleton className="h-64" /></div>
  if (task.isError) return <div className="mx-auto max-w-5xl px-8 py-10"><ErrorState error={task.error} onRetry={() => void task.refetch()} /></div>
  const t = task.data!
  const latestRun = [...(runs.data?.items ?? [])].sort((a, b) => b.attempt - a.attempt)[0]
  const memory = parseMemoryCitation(latestRun?.context_snapshot?.sections.find((s) => s.key === 'memory')?.summary)
  const memoryLoaded = latestRun?.context_snapshot?.sections.some((s) => s.key === 'memory' && s.status === 'loaded') ?? false
  const canEdit = ['owner', 'admin', 'editor'].includes(workspace?.role ?? '')

  return (
    <div className="space-y-6">
      <div>
        <Link to="/ai-team" className="text-[12.5px] text-fg-muted hover:text-mist-300">
          ← 返回任务中心
        </Link>
        <div className="mt-2 flex items-start justify-between">
          <div>
            <h1 className="font-display text-2xl text-mist-100">
              <span title={`${t.agent_key} / ${t.task_type}`}>{taskTitle(t.agent_key, t.task_type)}</span>
            </h1>
            <p className="mt-1 font-mono text-[11.5px] text-fg-muted">{t.id}</p>
          </div>
          <div className="flex items-center gap-2">
            <StatusPill status={t.status} />
            {(t.status === 'queued' || t.status === 'running') && (
              <Button size="sm" variant="outline" onClick={() => cancel.mutate()} loading={cancel.isPending}>
                取消
              </Button>
            )}
            {t.status === 'failed' && (
              <Button size="sm" onClick={() => retry.mutate()} loading={retry.isPending}>
                重试（{t.attempts}/{t.max_attempts}）
              </Button>
            )}
          </div>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-4">
        {[
          ['模型', `${t.model_provider ?? '—'} / ${t.model_name ?? '—'}`],
          ['耗时', t.duration_ms ? `${(t.duration_ms / 1000).toFixed(2)}s` : '—'],
          ['Token', `${t.prompt_tokens ?? 0} + ${t.completion_tokens ?? 0}`],
          ['Prompt 版本', `${t.agent_version} / ${t.prompt_version}`],
        ].map(([k, v]) => (
          <Card key={k} className="p-4">
            <p className="text-[11.5px] text-fg-muted">{k}</p>
            <p className="mt-1 text-[13.5px] text-mist-100">{v}</p>
          </Card>
        ))}
      </div>

      {t.status === 'failed' ? (
        <Card className="border-ember-500/30 bg-ember-500/5 p-4">
          <p className="text-[13px] text-ember-400">
            失败原因：{t.error_code} — {t.error_message}
          </p>
        </Card>
      ) : null}

      <section>
        <h2 className="mb-2 font-display text-lg text-mist-100">输出工件</h2>
        {t.output_json ? (
          <Card className="p-4">
            <OutputSummary artifactType={t.artifact_type} output={t.output_json} />
            <RawJson value={t.output_json} />
          </Card>
        ) : (
          <p className="text-[13px] text-fg-muted">暂无输出（任务未成功）。</p>
        )}
        {t.warnings.length > 0 ? (
          <ul className="mt-3 space-y-1 text-[12.5px] text-gold-400">
            {t.warnings.map((w, i) => (
              <li key={i}>⚠ {w}</li>
            ))}
          </ul>
        ) : null}
      </section>

      <section className="grid gap-4 md:grid-cols-2">
        <Card className="p-4">
          <h2 className="font-display text-[16px] text-mist-100">上下文装配</h2>
          <p className="mt-1 text-[11.5px] text-fg-muted">Context Builder 实际加载了哪些章节</p>
          {memory ? (
            <MemoryCitations summary={memory}>
              {(item) => (
                <CitationJudge
                  ws={ws}
                  taskId={t.id}
                  item={item}
                  existing={citationFeedback.data?.find((row) => row.citation_id === String(item.id ?? ''))}
                  canEdit={canEdit}
                />
              )}
            </MemoryCitations>
          ) : memoryLoaded ? (
            <p className="mt-3 text-[11.5px] text-gold-400">该历史快照没有可解析的来源明细，不能据此推断知识是否被引用。</p>
          ) : null}
          <ul className="mt-3 space-y-1.5 text-[12.5px]">
            {latestRun?.context_snapshot?.sections.map((s) => (
              <li key={s.key} className="flex items-center justify-between gap-3">
                <span className="text-mist-200" title={s.key}>
                  {contextSectionLabel(s.key)}
                </span>
                <span className={s.status === 'loaded' ? 'text-moss-400' : 'text-fg-muted'}>
                  {s.status === 'loaded' ? '已加载' : s.status === 'absent' ? '未请求' : '未实现'}
                </span>
              </li>
            )) ?? <li className="text-fg-muted">暂无运行记录</li>}
          </ul>
        </Card>

        <Card className="p-4">
          <h2 className="font-display text-[16px] text-mist-100">生命周期事件</h2>
          <ol className="mt-3 space-y-1.5 text-[12.5px]">
            {events.data?.items.map((e) => (
              <li key={e.id} className="flex items-center justify-between gap-3">
                <span className="text-mist-200" title={e.event_type}>
                  {eventLabel(e.event_type)}
                </span>
                <span className="text-fg-muted">{formatTime(e.created_at)}</span>
              </li>
            )) ?? null}
          </ol>
        </Card>
      </section>

      {['succeeded', 'failed', 'cancelled'].includes(t.status) ? <TaskFeedbackPanel ws={ws} taskId={t.id} /> : null}

      <section>
        <h2 className="mb-2 font-display text-lg text-mist-100">尝试记录</h2>
        <div className="overflow-hidden rounded-xl border border-ink-700">
          <table className="w-full text-left text-[13px]">
            <thead className="bg-ink-900/80 text-[11.5px] uppercase tracking-wider text-fg-muted">
              <tr>
                <th className="px-4 py-2.5">#</th>
                <th className="px-4 py-2.5">状态</th>
                <th className="px-4 py-2.5">耗时</th>
                <th className="px-4 py-2.5">schema 修复</th>
                <th className="px-4 py-2.5">错误</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-800">
              {runs.data?.items.map((r) => (
                <tr key={r.id} className="bg-ink-900/30">
                  <td className="px-4 py-2.5 text-mist-100">{r.attempt}</td>
                  <td className="px-4 py-2.5">
                    <StatusPill status={r.status} />
                  </td>
                  <td className="px-4 py-2.5 text-mist-300">{r.duration_ms ? `${(r.duration_ms / 1000).toFixed(2)}s` : '—'}</td>
                  <td className="px-4 py-2.5 text-mist-300">{r.validation_repair_attempted ? '是' : '否'}</td>
                  <td className="px-4 py-2.5 font-mono text-[11.5px] text-ember-400">
                    {r.error_json ? String(r.error_json.code ?? '') : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}


const CITATION_DECISIONS: { value: CitationDecision; label: string }[] = [
  { value: 'used', label: '有用/采用' },
  { value: 'not_used', label: '未采用' },
  { value: 'uncertain', label: '不确定' },
]

function CitationJudge({
  ws,
  taskId,
  item,
  existing,
  canEdit,
}: {
  ws: string
  taskId: string
  item: { id?: unknown }
  existing?: CitationFeedback | undefined
  canEdit: boolean
}) {
  const qc = useQueryClient()
  const [decision, setDecision] = useState<CitationDecision>(existing?.decision ?? 'uncertain')
  const [note, setNote] = useState(existing?.note ?? '')
  const current = existing?.decision ?? 'uncertain'
  const dirty = decision !== current || note !== (existing?.note ?? '')
  const citationId = typeof item.id === 'string' ? item.id : ''
  const save = useMutation({
    mutationFn: () =>
      request<CitationFeedback>(`/api/v1/workspaces/${ws}/ai-tasks/${taskId}/citation-feedback`, {
        method: 'PUT',
        body: JSON.stringify({ citation_id: citationId, decision, note: note.trim() || null }),
      }),
    onSuccess: (saved) => {
      qc.setQueryData<CitationFeedback[]>(['task-citation-feedback', ws, taskId], (rows) => [
        ...(rows ?? []).filter((row) => row.citation_id !== saved.citation_id),
        saved,
      ])
      setNote(saved.note ?? '')
    },
  })
  return (
    <div className="mt-2 border-t border-ink-800 pt-2">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[11px] text-fg-muted">人工引用判断（观察证据）</span>
        {CITATION_DECISIONS.map((option) => (
          <label key={option.value} className="text-[11.5px] text-mist-300">
            <input
              type="radio"
              name={`citation-${taskId}-${citationId}`}
              value={option.value}
              checked={decision === option.value}
              disabled={!canEdit}
              onChange={() => setDecision(option.value)}
              className="mr-1"
            />
            {option.label}
          </label>
        ))}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <input
          value={note}
          onChange={(e) => setNote(e.target.value)}
          disabled={!canEdit}
          placeholder="可选说明（最多 2000 字）"
          maxLength={2000}
          className="min-w-56 flex-1 rounded-md border border-ink-700 bg-ink-900 px-2 py-1 text-[11.5px] text-mist-100"
        />
        {canEdit ? (
          <Button size="sm" variant="outline" loading={save.isPending} disabled={!citationId || !dirty} onClick={() => save.mutate()}>
            保存判断
          </Button>
        ) : null}
        <span className="text-[11px] text-fg-muted">
          {existing ? `已判断：${CITATION_DECISIONS.find((d) => d.value === current)?.label ?? current}` : '尚未判断'}
        </span>
      </div>
      {save.isError ? <p className="mt-1 text-[11.5px] text-ember-400">保存失败，请检查权限或任务状态。</p> : null}
    </div>
  )
}


const RATING_OPTIONS = [
  { value: 'useful', label: '有用' },
  { value: 'not_useful', label: '无用' },
] as const

const OUTCOME_OPTIONS = [
  { value: 'accepted', label: '采纳' },
  { value: 'edited', label: '修改后使用' },
  { value: 'rejected', label: '未采用' },
  { value: 'reported', label: '报告问题' },
  { value: 'none', label: '仅评价' },
] as const

type Feedback = {
  id: string
  task_id: string
  agent_key: string
  agent_version_id: string | null
  rating: 'useful' | 'not_useful'
  outcome: 'accepted' | 'edited' | 'rejected' | 'reported' | 'none'
  tags: string[]
  comment: string | null
  created_by: string
  created_at: string
  updated_at: string
}

type FeedbackDraft = {
  rating: Feedback['rating']
  outcome: Feedback['outcome']
  tags: string
  comment: string
}

function draftFromFeedback(feedback: Feedback | undefined): FeedbackDraft {
  return {
    rating: feedback?.rating ?? 'useful',
    outcome: feedback?.outcome ?? 'none',
    tags: feedback?.tags.join(', ') ?? '',
    comment: feedback?.comment ?? '',
  }
}

function TaskFeedbackPanel({ ws, taskId }: { ws: string; taskId: string }) {
  const qc = useQueryClient()
  const [draft, setDraft] = useState<FeedbackDraft | null>(null)
  const existing = useQuery({
    queryKey: ['task-feedback', ws, taskId],
    queryFn: () => request<Feedback[]>(`/api/v1/workspaces/${ws}/ai-tasks/${taskId}/feedback`),
  })
  const mine = existing.data?.[0]
  const values = draft ?? draftFromFeedback(mine)
  const updateDraft = (patch: Partial<FeedbackDraft>) => setDraft({ ...values, ...patch })
  const save = useMutation({
    mutationFn: () =>
      request<Feedback>(`/api/v1/workspaces/${ws}/ai-tasks/${taskId}/feedback`, {
        method: 'PUT',
        body: JSON.stringify({
          rating: values.rating,
          outcome: values.outcome,
          tags: values.tags
            .split(',')
            .map((tag) => tag.trim())
            .filter(Boolean),
          comment: values.comment.trim() || null,
        }),
      }),
    onSuccess: (saved) => {
      qc.setQueryData(['task-feedback', ws, taskId], [saved])
      setDraft(null)
    },
  })
  return (
    <Card className="p-4">
      <h2 className="font-display text-[16px] text-mist-100">任务反馈</h2>
      <p className="mt-1 text-[11.5px] text-fg-muted">
        记录人工判断，用于后续解释版本差异；不会自动训练模型、修改提示词或审批内容。
      </p>
      <div className="mt-4 grid gap-3 md:grid-cols-2">
        <label className="text-[12.5px] text-fg-muted">
          评价
          <select
            value={values.rating}
            onChange={(e) => updateDraft({ rating: e.target.value as FeedbackDraft['rating'] })}
            className="mt-1 block w-full rounded-md border border-ink-700 bg-ink-900 px-2 py-1.5 text-mist-100"
          >
            {RATING_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>
        </label>
        <label className="text-[12.5px] text-fg-muted">
          处理结果
          <select
            value={values.outcome}
            onChange={(e) => updateDraft({ outcome: e.target.value as FeedbackDraft['outcome'] })}
            className="mt-1 block w-full rounded-md border border-ink-700 bg-ink-900 px-2 py-1.5 text-mist-100"
          >
            {OUTCOME_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>
        </label>
        <label className="text-[12.5px] text-fg-muted md:col-span-2">
          标签（逗号分隔，英文小写）
          <input
            value={values.tags}
            onChange={(e) => updateDraft({ tags: e.target.value })}
            placeholder="hook, brand-fit"
            className="mt-1 block w-full rounded-md border border-ink-700 bg-ink-900 px-2 py-1.5 text-mist-100"
          />
        </label>
        <label className="text-[12.5px] text-fg-muted md:col-span-2">
          说明（可选）
          <textarea
            value={values.comment}
            onChange={(e) => updateDraft({ comment: e.target.value })}
            maxLength={2000}
            rows={3}
            className="mt-1 block w-full rounded-md border border-ink-700 bg-ink-900 px-2 py-1.5 text-mist-100"
          />
        </label>
      </div>
      <div className="mt-3 flex items-center gap-3">
        <Button size="sm" onClick={() => save.mutate()} loading={save.isPending}>保存反馈</Button>
        <span className="text-[11.5px] text-fg-muted">
          {mine ? `已记录 · 版本 ${mine.agent_version_id ?? '未快照'}` : '尚未提交'}
        </span>
      </div>
      {save.isError ? (
        <p className="mt-2 text-[12.5px] text-ember-400">反馈保存失败，请检查标签格式和权限。</p>
      ) : null}
    </Card>
  )
}
