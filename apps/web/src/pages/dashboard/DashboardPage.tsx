import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, EmptyState, ErrorState, Field, Skeleton, StatusPill, formatTime, inputClass } from '../../components/ui/primitives'
import { request, type AiTask, type Page } from '../../lib/api-client'
import { useAuth, useWorkspaceId } from '../../lib/auth'
import { taskTitle, taskTypeLabel } from '../../lib/labels'

type Stats = { statuses: Record<string, number> }

export function DashboardPage() {
  const ws = useWorkspaceId()
  const { workspace, me } = useAuth()
  const qc = useQueryClient()
  const [instruction, setInstruction] = useState('主题词：服装店升级实战')

  const stats = useQuery({ queryKey: ['stats', ws], queryFn: () => request<Stats>(`/api/v1/workspaces/${ws}/ai-tasks/stats`) })
  const tasks = useQuery({
    queryKey: ['tasks', ws],
    queryFn: () => request<Page<AiTask>>(`/api/v1/workspaces/${ws}/ai-tasks?limit=8`),
    refetchInterval: (q) => (q.state.data?.items.some((t) => t.status === 'queued' || t.status === 'running') ? 2000 : false),
  })

  const probe = useMutation({
    mutationFn: () =>
      request<{ task_id: string }>(`/api/v1/workspaces/${ws}/ai-tasks`, {
        method: 'POST',
        body: { task_type: 'runtime_probe', input: { instruction } },
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['tasks', ws] })
      void qc.invalidateQueries({ queryKey: ['stats', ws] })
      setTimeout(() => {
        void qc.invalidateQueries({ queryKey: ['tasks', ws] })
        void qc.invalidateQueries({ queryKey: ['stats', ws] })
      }, 2500)
    },
  })

  const counts = stats.data?.statuses ?? {}
  const attention = (tasks.data?.items ?? []).filter((t) => t.status === 'failed')
  const running = (tasks.data?.items ?? []).filter((t) => t.status === 'running' || t.status === 'queued')

  return (
    <div className="mx-auto max-w-6xl px-8 py-10">
      <header className="mb-8 flex items-end justify-between">
        <div>
          <p className="text-[11px] uppercase tracking-[0.25em] text-ink-500">Dashboard</p>
          <h1 className="mt-1 font-display text-[28px] text-mist-100">工作台</h1>
          <p className="mt-1 text-[13px] text-mist-300">
            {workspace?.workspace.name} · 时区 {workspace?.workspace.timezone} · 以 {me?.user.display_name || me?.user.email} 身份操作
          </p>
        </div>
        <Link to="/ai-team" className="text-[13px] text-ember-400 hover:underline">
          打开 AI 团队控制台 →
        </Link>
      </header>

      <div className="mb-8 grid grid-cols-2 gap-4 md:grid-cols-4">
        {[
          { label: '进行中', value: (counts.running ?? 0) + (counts.queued ?? 0), tone: 'text-gold-400' },
          { label: '已完成', value: counts.succeeded ?? 0, tone: 'text-moss-400' },
          { label: '失败待处理', value: counts.failed ?? 0, tone: 'text-ember-400' },
          { label: '已取消', value: counts.cancelled ?? 0, tone: 'text-mist-300' },
        ].map((kpi) => (
          <Card key={kpi.label} className="p-5">
            <p className="text-[12px] text-ink-500">{kpi.label}</p>
            <p className={`mt-2 font-display text-3xl ${kpi.tone}`}>{stats.isLoading ? '—' : kpi.value}</p>
          </Card>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <section>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-display text-lg text-mist-100">最近任务</h2>
            <Link to="/ai-team" className="text-[12.5px] text-mist-300 hover:text-mist-100">
              查看全部
            </Link>
          </div>
          {tasks.isLoading ? (
            <div className="space-y-2">
              <Skeleton className="h-16" />
              <Skeleton className="h-16" />
            </div>
          ) : tasks.isError ? (
            <ErrorState error={tasks.error} onRetry={() => void tasks.refetch()} />
          ) : (tasks.data?.items.length ?? 0) === 0 ? (
            <EmptyState title="还没有任何 AI 任务" body="在右侧发起一次运行时自检，验证模型接入、上下文装配与 schema 校验是否打通。" />
          ) : (
            <div className="divide-y divide-ink-800 overflow-hidden rounded-xl border border-ink-700">
              {tasks.data?.items.map((t) => (
                <Link
                  key={t.id}
                  to={`/ai-team/tasks/${t.id}`}
                  className="flex items-center justify-between gap-4 bg-ink-900/40 px-4 py-3 transition-colors hover:bg-ink-800/60"
                >
                  <div className="min-w-0">
                    <p className="truncate text-[13.5px] text-mist-100">
                      <span title={`${t.agent_key} · ${t.task_type}`}>{taskTitle(t.agent_key, t.task_type)}</span>
                    </p>
                    <p className="mt-0.5 text-[11.5px] text-ink-500">
                      {formatTime(t.created_at)} · {t.model_name ?? '—'} · {t.attempts}/{t.max_attempts} 次
                    </p>
                  </div>
                  <StatusPill status={t.status} />
                </Link>
              ))}
            </div>
          )}
        </section>

        <section className="space-y-6">
          <Card className="p-5">
            <h2 className="font-display text-lg text-mist-100">下一步动作</h2>
            {attention.length > 0 ? (
              <ul className="mt-3 space-y-2 text-[13px]">
                {attention.map((t) => (
                  <li key={t.id}>
                    <Link to={`/ai-team/tasks/${t.id}`} className="text-ember-400 hover:underline">
                      失败任务待重试：{taskTypeLabel(t.task_type)}（{t.error_code ?? '错误'}）
                    </Link>
                  </li>
                ))}
              </ul>
            ) : running.length > 0 ? (
              <p className="mt-3 text-[13px] text-gold-400">{running.length} 个任务正在执行…</p>
            ) : (
              <p className="mt-3 text-[13px] text-ink-500">暂无阻塞项。</p>
            )}
          </Card>

          <Card className="p-5">
            <h2 className="font-display text-lg text-mist-100">运行时自检</h2>
            <p className="mt-1 text-[12.5px] text-mist-300">
              用真实模型跑一次受控任务，验证：上下文装配 → 模型调用 → schema 校验 → 落库 → 追踪可见。
            </p>
            <div className="mt-4 space-y-3">
              <Field label="主题词 / 指令">
                <input className={inputClass} value={instruction} onChange={(e) => setInstruction(e.target.value)} />
              </Field>
              <Button onClick={() => probe.mutate()} loading={probe.isPending} className="w-full">
                发起自检任务
              </Button>
              {probe.isError ? <p className="text-[12.5px] text-ember-400">{(probe.error as Error).message}</p> : null}
              {probe.isSuccess ? (
                <Link to={`/ai-team/tasks/${probe.data.task_id}`} className="block text-[12.5px] text-moss-400 hover:underline">
                  任务已创建，查看详情 →
                </Link>
              ) : null}
            </div>
          </Card>
        </section>
      </div>
    </div>
  )
}
