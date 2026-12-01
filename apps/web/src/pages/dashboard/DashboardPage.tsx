import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, EmptyState, ErrorState, Field, Skeleton, StatusPill, formatTime, inputClass } from '../../components/ui/primitives'
import { request, type AiTask, type Page } from '../../lib/api-client'
import { useAuth, useWorkspaceId } from '../../lib/auth'
import { CONTENT_STATUS_LABELS, CONTENT_STATUS_TONE } from '../../lib/content-types'
import type { DashboardActionKind, DashboardSummary } from '../../lib/dashboard-types'
import { taskTypeLabel, platformLabel } from '../../lib/labels'

type Stats = { statuses: Record<string, number> }

const ACTION_LABELS: Record<DashboardActionKind, string> = {
  overdue_publish: '已过计划发布时间',
  needs_review: '等待审核',
  in_production: '制作中',
  publish_preparation: '本周待发布',
}

const ACTION_TONES: Record<DashboardActionKind, string> = {
  overdue_publish: 'border-ember-500/30 bg-ember-500/5',
  needs_review: 'border-gold-400/30 bg-gold-400/5',
  in_production: 'border-ink-600 bg-ink-900/40',
  publish_preparation: 'border-moss-400/30 bg-moss-400/5',
}

const PIPELINE_LABELS = ['draft', 'ready', 'in_production', 'production_ready', 'review', 'revision_requested', 'approved', 'scheduled']
const POST_REVIEW_LABELS = ['published', 'analyzed']

export function DashboardPage() {
  const ws = useWorkspaceId()
  const { workspace, me } = useAuth()
  const qc = useQueryClient()
  const [instruction, setInstruction] = useState('主题词：服装店升级实战')

  const dashboard = useQuery({
    queryKey: ['dashboard', ws],
    queryFn: () => request<DashboardSummary>(`/api/v1/workspaces/${ws}/dashboard`),
  })
  const tasks = useQuery({
    queryKey: ['tasks', ws, 'dashboard-runtime'],
    queryFn: () => request<Page<AiTask>>(`/api/v1/workspaces/${ws}/ai-tasks?limit=8`),
    refetchInterval: (q) => (q.state.data?.items.some((t) => t.status === 'queued' || t.status === 'running') ? 2000 : false),
  })
  const stats = useQuery({ queryKey: ['stats', ws], queryFn: () => request<Stats>(`/api/v1/workspaces/${ws}/ai-tasks/stats`) })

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

  // Recent runtime state is a soft signal: a stale failed attempt should not override
  // the business summary when the task has since been retried successfully.
  const latestByTaskType = new Map<string, AiTask>()
  for (const task of tasks.data?.items ?? []) {
    if (!latestByTaskType.has(task.task_type)) latestByTaskType.set(task.task_type, task)
  }
  const latestTasks = [...latestByTaskType.values()]
  const failedTasks = latestTasks.filter((t) => t.status === 'failed')
  const runningTasks = latestTasks.filter((t) => t.status === 'running' || t.status === 'queued')
  const counts = stats.data?.statuses ?? {}
  const data = dashboard.data
  const pipelineTotal = data ? Object.values(data.pipeline).reduce((a, b) => a + b, 0) : 0

  return (
    <div className="mx-auto max-w-6xl px-8 py-10">
      <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="mt-1 font-display text-[28px] text-mist-100">工作台</h1>
          <p className="mt-1 text-[13px] text-mist-300">
            {workspace?.workspace.name} · 时区 {workspace?.workspace.timezone} · 以 {me?.user.display_name || me?.user.email} 身份操作
          </p>
        </div>
        <Link to="/ai-team" className="text-[13px] text-ember-400 hover:underline">
          打开 AI 团队控制台 →
        </Link>
      </header>

      {dashboard.isLoading ? (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
          </div>
          <Skeleton className="h-48" />
          <Skeleton className="h-56" />
        </div>
      ) : dashboard.isError ? (
        <ErrorState error={dashboard.error} onRetry={() => void dashboard.refetch()} />
      ) : data ? (
        <>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Kpi label="活跃项目" value={data.active_projects.length} hint="规划中 / 进行中 / 已暂停" tone="text-mist-100" />
            <Kpi label="本周已发布" value={data.week.published} hint={`周起点 ${data.week.start}`} tone="text-moss-400" />
            <Kpi label="本周待发布" value={data.week.upcoming_publishes} hint="已批准或已排期" tone="text-gold-400" />
            <Kpi label="内容管线" value={pipelineTotal} hint="未归档内容总数" tone="text-mist-100" />
          </div>

          <div className="mt-8 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
            <div className="space-y-6">
              <section>
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="font-display text-lg text-mist-100">下一步动作</h2>
                  <span className="text-[12px] text-fg-muted">{data.next_actions.length} 项</span>
                </div>
                {data.next_actions.length === 0 ? (
                  <EmptyState
                    title="当前没有待处理动作"
                    body="没有逾期发布、待审核或待发布的内容。可以从选题或项目继续推进。"
                    action={
                      <Link to="/projects" className="text-[13px] text-ember-400 hover:underline">
                        查看项目 →
                      </Link>
                    }
                  />
                ) : (
                  <div className="space-y-2">
                    {data.next_actions.map((action) => (
                      <Link
                        key={`${action.kind}:${action.content_id}`}
                        to={`/contents/${action.content_id}`}
                        className={`flex items-center justify-between gap-4 rounded-xl border px-4 py-3 transition-colors hover:border-ink-500 ${ACTION_TONES[action.kind]}`}
                      >
                        <div className="min-w-0">
                          <p className="truncate text-[13.5px] text-mist-100">{action.title}</p>
                          <p className="mt-0.5 text-[11.5px] text-fg-muted">
                            {ACTION_LABELS[action.kind]}
                            {action.at ? ` · ${formatTime(action.at)}` : ''}
                          </p>
                        </div>
                        <span className="shrink-0 text-[12.5px] text-mist-300">处理 →</span>
                      </Link>
                    ))}
                  </div>
                )}
              </section>

              <section>
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="font-display text-lg text-mist-100">最近内容</h2>
                  <Link to="/contents" className="text-[12.5px] text-mist-300 hover:text-mist-100">
                    查看全部
                  </Link>
                </div>
                {data.recent_contents.length === 0 ? (
                  <EmptyState title="还没有内容" body="从选题转为内容后，最近编辑与指标会出现在这里。" />
                ) : (
                  <div className="divide-y divide-ink-800 overflow-hidden rounded-xl border border-ink-700">
                    {data.recent_contents.map((content) => (
                      <Link
                        key={content.id}
                        to={`/contents/${content.id}`}
                        className="flex items-center justify-between gap-4 bg-ink-900/40 px-4 py-3 transition-colors hover:bg-ink-800/60"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-[13.5px] text-mist-100">{content.title}</p>
                          <p className="mt-0.5 text-[11.5px] text-fg-muted">
                            {platformLabel(content.platform)} · 更新于 {formatTime(content.updated_at)} ·{' '}
                            {content.latest_metric_views === null
                              ? '暂无单条指标'
                              : `最近播放 ${content.latest_metric_views.toLocaleString('zh-CN')}`}
                          </p>
                        </div>
                        <StatusPill
                          status={CONTENT_STATUS_TONE[content.status] ?? 'queued'}
                          label={CONTENT_STATUS_LABELS[content.status] ?? content.status}
                        />
                      </Link>
                    ))}
                  </div>
                )}
              </section>

              <section>
                <h2 className="mb-3 font-display text-lg text-mist-100">活跃项目</h2>
                {data.active_projects.length === 0 ? (
                  <EmptyState title="暂无活跃项目" body="创建品牌与项目后，这里会展示目标、平台和周期。" />
                ) : (
                  <div className="grid gap-2 sm:grid-cols-2">
                    {data.active_projects.map((project) => (
                      <Link
                        key={project.id}
                        to={`/projects/${project.id}`}
                        className="rounded-xl border border-ink-700 bg-ink-900/40 px-4 py-3 transition-colors hover:border-ink-500"
                      >
                        <p className="truncate text-[13.5px] text-mist-100">{project.name}</p>
                        <p className="mt-0.5 text-[11.5px] text-fg-muted">
                          {platformLabel(project.primary_platform)} · {project.objective}
                          {project.end_date ? ` · 至 ${project.end_date}` : ''}
                        </p>
                      </Link>
                    ))}
                  </div>
                )}
              </section>
            </div>

            <aside className="space-y-6">
              <Card className="p-5">
                <h2 className="font-display text-lg text-mist-100">AI 洞察</h2>
                {data.insight ? (
                  <div className="mt-3">
                    <p className="text-[13px] leading-relaxed text-mist-200">{data.insight.title}</p>
                    <p className="mt-2 text-[11.5px] text-fg-muted">
                      置信度 {data.insight.confidence ?? '—'} · {formatTime(data.insight.created_at)}
                    </p>
                    <Link to="/analytics" className="mt-3 inline-block text-[12.5px] text-ember-400 hover:underline">
                      查看来源与分析 →
                    </Link>
                  </div>
                ) : (
                  <p className="mt-3 text-[13px] text-fg-muted">暂无待处理洞察。导入指标并完成复盘后，这里会展示一条可追溯的建议。</p>
                )}
              </Card>

              <Card className="p-5">
                <h2 className="font-display text-lg text-mist-100">内容管线</h2>
                <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-[12.5px]">
                  {PIPELINE_LABELS.map((status) => (
                    <div key={status} className="flex items-center justify-between border-b border-ink-800 pb-1.5">
                      <dt className="text-fg-muted">{CONTENT_STATUS_LABELS[status]}</dt>
                      <dd className="text-mist-200">{data.pipeline[status] ?? 0}</dd>
                    </div>
                  ))}
                </dl>
                <h3 className="mt-5 text-[12.5px] font-medium text-mist-300">发布复盘</h3>
                <div className="mt-2 flex gap-4 text-[12.5px]">
                  {POST_REVIEW_LABELS.map((status) => (
                    <span key={status} className="text-fg-muted">
                      {CONTENT_STATUS_LABELS[status]} <span className="text-mist-200">{data.post_review[status] ?? 0}</span>
                    </span>
                  ))}
                </div>
              </Card>

              {failedTasks.length > 0 || runningTasks.length > 0 ? (
                <Card className="p-5">
                  <h2 className="font-display text-lg text-mist-100">运行时提醒</h2>
                  <ul className="mt-3 space-y-2 text-[12.5px]">
                    {failedTasks.map((t) => (
                      <li key={t.id}>
                        <Link to={`/ai-team/tasks/${t.id}`} className="text-ember-400 hover:underline">
                          失败任务待重试：{taskTypeLabel(t.task_type)}（{t.error_code ?? '未知错误'}）
                        </Link>
                      </li>
                    ))}
                    {runningTasks.map((t) => (
                      <li key={t.id}>
                        <Link to={`/ai-team/tasks/${t.id}`} className="text-gold-400 hover:underline">
                          正在执行：{taskTypeLabel(t.task_type)}
                        </Link>
                      </li>
                    ))}
                  </ul>
                </Card>
              ) : null}

              <Card className="p-5">
                <h2 className="font-display text-lg text-mist-100">运行时自检</h2>
                <p className="mt-1 text-[12px] text-mist-300">验证上下文装配 → 模型调用 → schema 校验 → 落库 → 追踪可见。</p>
                <div className="mt-3 space-y-3">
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
                  <p className="text-[11.5px] text-fg-muted">
                    AI 任务累计：完成 {counts.succeeded ?? 0} · 失败 {counts.failed ?? 0} · 取消 {counts.cancelled ?? 0}
                  </p>
                </div>
              </Card>
            </aside>
          </div>
        </>
      ) : null}
    </div>
  )
}

function Kpi({ label, value, hint, tone }: { label: string; value: number; hint: string; tone: string }) {
  return (
    <Card className="p-5">
      <p className="text-[12px] text-fg-muted">{label}</p>
      <p className={`mt-2 font-display text-3xl ${tone}`}>{value}</p>
      <p className="mt-1 text-[11px] text-fg-muted">{hint}</p>
    </Card>
  )
}
