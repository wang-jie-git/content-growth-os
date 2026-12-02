import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactElement } from 'react'
import { Link, Route, Routes } from 'react-router-dom'
import { Button, Card, EmptyState, ErrorState, Skeleton, StatusPill, formatTime } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type AgentCard, type AiTask, type Page, type ToolCard } from '../../lib/api-client'
import { useAuth, useWorkspaceId } from '../../lib/auth'
import { TaskDetailPage } from './TaskDetailPage'
import { AuditChainNotice } from './AuditChainNotice'
import { AgentCoverageMatrix } from './AgentCoverageMatrix'
import { EvaluationCenter } from './EvaluationCenter'
import { SkillsLibrary } from './SkillsLibrary'
import { FeedbackSummaryPanel } from './FeedbackSummaryPanel'
import { CommandCenter } from './CommandCenter'
import { DynamicPlanner } from './DynamicPlanner'
import { AiSettings } from './AiSettings'
import { UsagePanel } from './UsagePanel'
import { MemoryPanel } from '../knowledge/MemoryPanel'
import { agentLabel, artifactLabel, taskStatusLabel, taskTypeLabel } from '../../lib/labels'

const TABS = [
  { key: 'command', label: 'Command Center' },
  { key: 'dynamic', label: '动态草案' },
  { key: 'tasks', label: '任务中心' },
  { key: 'agents', label: 'Agent 团队' },
  { key: 'coverage', label: '覆盖矩阵' },
  { key: 'tools', label: '工具注册表' },
  { key: 'evaluations', label: '评测中心' },
  { key: 'skills', label: 'Skills 库' },
  { key: 'memories', label: 'Knowledge & Memory' },
  { key: 'feedback', label: '反馈汇总' },
  { key: 'usage', label: '用量与成本' },
  { key: 'settings', label: 'AI 设置' },
] as const

const TAB_CONTENT: Record<(typeof TABS)[number]['key'], (ws: string) => ReactElement> = {
  command: (ws) => <CommandCenter ws={ws} />,
  dynamic: (ws) => <DynamicPlanner ws={ws} />,
  tasks: (ws) => <TaskList ws={ws} />,
  agents: (ws) => <AgentList ws={ws} />,
  coverage: (ws) => <AgentCoverageMatrix ws={ws} />,
  tools: (ws) => <ToolList ws={ws} />,
  evaluations: (ws) => <EvaluationCenter ws={ws} />,
  skills: (ws) => <SkillsLibrary ws={ws} />,
  memories: () => <KnowledgeAndMemoryPanel />,
  feedback: () => <FeedbackSummaryPanel />,
  usage: (ws) => <UsagePanel ws={ws} />,
  settings: (ws) => <AiSettings ws={ws} />,
}

export function AiTeamPage() {
  const ws = useWorkspaceId()
  const [tab, setTab] = useState<(typeof TABS)[number]['key']>('command')

  return (
    <div className="mx-auto max-w-6xl px-8 py-10">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="mt-1 font-display text-[28px] text-mist-100">AI 内容团队</h1>
        </div>
        <div className="flex flex-wrap gap-1 rounded-md border border-ink-700 p-0.5 text-[12.5px]">
          {TABS.map((t) => (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={cx('rounded px-3 py-1.5', tab === t.key ? 'bg-ink-700 text-mist-100' : 'text-fg-muted hover:text-mist-300')}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      <Routes>
        <Route index element={TAB_CONTENT[tab](ws)} />
        <Route path="tasks/:taskId" element={<TaskDetailPage />} />
      </Routes>
    </div>
  )
}

function TaskList({ ws }: { ws: string }) {
  const [status, setStatus] = useState<string>('')
  const [offset, setOffset] = useState(0)
  const pageSize = 20
  const q = useQuery({
    queryKey: ['tasks', ws, status, offset],
    queryFn: () =>
      request<Page<AiTask>>(`/api/v1/workspaces/${ws}/ai-tasks`, {
        params: { limit: pageSize, offset, ...(status ? { status } : {}) },
      }),
    refetchInterval: (query) =>
      query.state.data?.items.some((t) => t.status === 'queued' || t.status === 'running') ? 2000 : false,
  })

  return (
    <div className="space-y-3">
      <div className="flex gap-1 text-[12.5px]">
        {['', 'queued', 'running', 'succeeded', 'failed', 'cancelled'].map((s) => (
          <button
            key={s || 'all'}
            onClick={() => {
              setStatus(s)
              setOffset(0)
            }}
            className={cx('rounded-full border px-3 py-1', status === s ? 'border-ember-500/50 text-mist-100' : 'border-ink-700 text-fg-muted')}
          >
            {s ? taskStatusLabel(s) : '全部'}
          </button>
        ))}
      </div>

      {q.isLoading ? (
        <Skeleton className="h-40" />
      ) : q.isError ? (
        <ErrorState error={q.error} onRetry={() => void q.refetch()} />
      ) : (q.data?.items.length ?? 0) === 0 ? (
        <EmptyState title="该状态下暂无任务" body="AI 任务会在你从工作台或后续页面发起时出现在这里。" />
      ) : (
        <div className="overflow-hidden rounded-xl border border-ink-700">
          <table className="w-full text-left text-[13px]">
            <thead className="bg-ink-900/80 text-[11.5px] uppercase tracking-wider text-fg-muted">
              <tr>
                <th className="px-4 py-2.5">Agent / 任务类型</th>
                <th className="px-4 py-2.5">状态</th>
                <th className="px-4 py-2.5">模型</th>
                <th className="px-4 py-2.5">耗时</th>
                <th className="px-4 py-2.5">尝试</th>
                <th className="px-4 py-2.5">创建时间</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-800">
              {q.data?.items.map((t) => (
                <tr key={t.id} className="bg-ink-900/30 hover:bg-ink-800/50">
                  <td className="px-4 py-2.5">
                    <Link to={`/ai-team/tasks/${t.id}`} className="text-mist-100 hover:text-ember-400">
                      <span title={t.agent_key}>{agentLabel(t.agent_key)}</span>
                    </Link>
                    <span className="ml-2 text-fg-muted" title={t.task_type}>{taskTypeLabel(t.task_type)}</span>
                  </td>
                  <td className="px-4 py-2.5">
                    <StatusPill status={t.status} />
                  </td>
                  <td className="px-4 py-2.5 text-mist-300">{t.model_name ?? '—'}</td>
                  <td className="px-4 py-2.5 text-mist-300">{t.duration_ms ? `${(t.duration_ms / 1000).toFixed(1)}s` : '—'}</td>
                  <td className="px-4 py-2.5 text-mist-300">
                    {t.attempts}/{t.max_attempts}
                  </td>
                  <td className="px-4 py-2.5 text-fg-muted">{formatTime(t.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {(q.data?.total ?? 0) > pageSize ? (
        <div className="flex items-center justify-between text-[12px] text-fg-muted">
          <span>共 {q.data?.total} 个任务</span>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - pageSize))}>
              上一页
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={!q.data?.next_cursor}
              onClick={() => setOffset(offset + pageSize)}
            >
              下一页
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  )
}

function AgentList({ ws }: { ws: string }) {
  const qc = useQueryClient()
  const { workspace } = useAuth()
  const role = workspace?.role ?? ''
  const canManage = role === 'owner' || role === 'admin'
  const [notice, setNotice] = useState<string | null>(null)
  const q = useQuery({ queryKey: ['agents', ws], queryFn: () => request<Page<AgentCard>>(`/api/v1/workspaces/${ws}/agents`) })
  const toggle = useMutation({
    mutationFn: ({ agentKey, enabled }: { agentKey: string; enabled: boolean }) =>
      request<{ agent_key: string; enabled: boolean }>(`/api/v1/workspaces/${ws}/agents/${agentKey}/enabled`, {
        method: 'PATCH',
        body: { enabled },
      }),
    onSuccess: (data) => {
      setNotice(`${agentLabel(data.agent_key)}已${data.enabled ? '启用' : '停用'}`)
      void qc.invalidateQueries({ queryKey: ['agents', ws] })
    },
    onError: (error: unknown) => setNotice(error instanceof Error ? error.message : '切换 Agent 状态失败'),
  })
  if (q.isLoading) return <Skeleton className="h-40" />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />
  const agents = q.data?.items ?? []
  const businessAgents = agents.filter((a) => a.category !== 'system')
  const systemAgents = agents.length - businessAgents.length
  const enabledCount = agents.filter((a) => a.enabled).length
  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-center justify-between gap-3 p-4">
        <div>
          <p className="font-display text-[16px] text-mist-100">
            {agents.length} 个注册 Agent
            <span className="ml-2 font-sans text-[12.5px] font-normal text-fg-muted">
              {businessAgents.length} 个业务角色 + {systemAgents} 个系统自检 · {enabledCount} 个已启用
            </span>
          </p>
          <p className="mt-1 text-[12px] text-fg-muted">
            停用后该工作区的新任务会被拒绝；历史任务与产出不受影响。注册与路由不等于全部权限：所有角色只产出提案或报告，审批与发布仍由人工完成。
          </p>
        </div>
      </Card>
      {notice ? (
        <div role="status" className="rounded-lg border border-ink-700 bg-ink-900/60 px-4 py-2 text-[12.5px] text-mist-200">
          {notice}
        </div>
      ) : null}
      <div className="grid gap-4 md:grid-cols-2">
      {agents.map((a) => (
        <Card key={a.agent_key} className="p-5">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="font-display text-[17px] text-mist-100">{a.name}</p>
              <p className="mt-0.5 font-mono text-[11.5px] text-fg-muted">
                <span title={a.agent_key}>{agentLabel(a.agent_key)}</span> · v{a.version}
              </p>
            </div>
            <div className="flex shrink-0 flex-col items-end gap-1.5">
              <span
                className={cx(
                  'rounded-full border px-2 py-0.5 text-[11px]',
                  a.enabled ? 'border-moss-400/30 bg-moss-400/10 text-moss-400' : 'border-ink-600 text-fg-muted',
                )}
              >
                {a.enabled ? '已启用' : '已停用'}
              </span>
              {canManage && a.category !== 'system' ? (
                <Button
                  variant="outline"
                  size="sm"
                  disabled={toggle.isPending && toggle.variables?.agentKey === a.agent_key}
                  onClick={() => toggle.mutate({ agentKey: a.agent_key, enabled: !a.enabled })}
                >
                  {a.enabled ? '停用' : '启用'}
                </Button>
              ) : null}
            </div>
          </div>
          <div className="mt-2">
            <span className="rounded-full border border-moss-400/30 bg-moss-400/10 px-2 py-0.5 text-[11px] text-moss-400">
              {a.human_review_policy}
            </span>
          </div>
          <p className="mt-3 text-[13px] leading-relaxed text-mist-300">{a.description}</p>
          <dl className="mt-4 space-y-1.5 text-[12px]">
            <div className="flex gap-2">
              <dt className="w-20 shrink-0 text-fg-muted">任务类型</dt>
              <dd className="text-mist-200">{a.task_types.map((x) => taskTypeLabel(x)).join('、')}</dd>
            </div>
            <div className="flex gap-2">
              <dt className="w-20 shrink-0 text-fg-muted">产出工件</dt>
              <dd className="text-mist-200">{artifactLabel(a.artifact_type)}</dd>
            </div>
            <div className="flex gap-2">
              <dt className="w-20 shrink-0 text-fg-muted">允许工具</dt>
              <dd className="font-mono text-mist-200">{a.allowed_tools.join(', ') || '（无）'}</dd>
            </div>
          </dl>
        </Card>
      ))}
      </div>
    </div>
  )
}

function ToolList({ ws }: { ws: string }) {
  const q = useQuery({ queryKey: ['tools', ws], queryFn: () => request<Page<ToolCard>>(`/api/v1/workspaces/${ws}/tools`) })
  if (q.isLoading) return <Skeleton className="h-40" />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />
  const riskColor: Record<string, string> = {
    read: 'text-moss-400 border-moss-400/30',
    propose_write: 'text-gold-400 border-gold-400/30',
    human_confirmed_write: 'text-gold-400 border-gold-400/30',
    restricted: 'text-ember-400 border-ember-500/30',
  }
  return (
    <div className="overflow-hidden rounded-xl border border-ink-700">
      <table className="w-full text-left text-[13px]">
        <thead className="bg-ink-900/80 text-[11.5px] uppercase tracking-wider text-fg-muted">
          <tr>
            <th className="px-4 py-2.5">工具</th>
            <th className="px-4 py-2.5">分类</th>
            <th className="px-4 py-2.5">风险等级</th>
            <th className="px-4 py-2.5">说明</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-ink-800">
          {q.data?.items.map((t) => (
            <tr key={t.tool_key} className="bg-ink-900/30">
              <td className="px-4 py-2.5 font-mono text-mist-100">{t.tool_key}</td>
              <td className="px-4 py-2.5 text-mist-300">{t.category}</td>
              <td className="px-4 py-2.5">
                <span className={cx('rounded-full border px-2 py-0.5 text-[11px]', riskColor[t.risk])}>{t.risk}</span>
              </td>
              <td className="px-4 py-2.5 text-mist-300">{t.description}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function KnowledgeAndMemoryPanel() {
  return (
    <div className="space-y-4">
      <Card className="p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="font-display text-[17px] text-mist-100">经验库与引用检查</p>
            <p className="mt-1 text-[12px] text-fg-muted">
              在经验库中维护已批准知识、查看出处和冲突证据；本页集中管理持久记忆与临时上下文。
            </p>
          </div>
          <Link to="/knowledge" className="text-[12.5px] text-ember-400 hover:underline">
            打开经验库 →
          </Link>
        </div>
      </Card>
      <AuditChainNotice kind="knowledge" />
      <MemoryPanel />
    </div>
  )
}
