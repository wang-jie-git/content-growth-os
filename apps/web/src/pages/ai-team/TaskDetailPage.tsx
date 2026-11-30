import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { Button, Card, ErrorState, Skeleton, StatusPill, formatTime } from '../../components/ui/primitives'
import { request, type AiTask, type Page, type TaskEvent, type TaskRun } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import { OutputSummary, RawJson } from './OutputSummary'
import { contextSectionLabel, eventLabel, taskTitle } from '../../lib/labels'

export function TaskDetailPage() {
  const { taskId } = useParams<{ taskId: string }>()
  const ws = useWorkspaceId()
  const qc = useQueryClient()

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
  const latestRun = runs.data?.items[runs.data.items.length - 1]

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
