import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import {
  Button,
  Card,
  ErrorState,
  Field,
  Skeleton,
  StatusPill,
  formatTime,
  inputClass,
} from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import {
  request,
  type AgentCard,
  type AgentEvaluation,
  type AgentEvaluationDetail,
  type AgentVersion,
  type EvalSuite,
  type Page,
} from '../../lib/api-client'
import { useAuth } from '../../lib/auth'
import { agentLabel, taskTypeLabel } from '../../lib/labels'
import { evaluationCreateBody } from '../../lib/agent-console'

const PAGE = 20
const EVAL_STATUS_LABELS: Record<string, string> = { running: '运行中', succeeded: '已通过基线', failed: '运行失败' }

export function EvaluationCenter({ ws }: { ws: string }) {
  const { workspace } = useAuth()
  const canRun = Boolean(workspace && workspace.role !== 'viewer')
  const qc = useQueryClient()
  const [offset, setOffset] = useState(0)
  const [offsetVersions, setOffsetVersions] = useState(0)
  const [selected, setSelected] = useState<string | null>(null)
  const [suiteKey, setSuiteKey] = useState('')
  const [agentKey, setAgentKey] = useState('')

  const suites = useQuery({
    queryKey: ['eval-suites', ws],
    queryFn: () => request<Page<EvalSuite>>(`/api/v1/workspaces/${ws}/agent-evaluation-suites`),
  })
  const agents = useQuery({
    queryKey: ['agents', ws],
    queryFn: () => request<Page<AgentCard>>(`/api/v1/workspaces/${ws}/agents`),
  })
  const evals = useQuery({
    queryKey: ['agent-evals', ws, offset],
    queryFn: () => request<Page<AgentEvaluation>>(`/api/v1/workspaces/${ws}/agent-evaluations`, { params: { limit: PAGE, offset } }),
  })
  const versions = useQuery({
    queryKey: ['agent-versions', ws, offsetVersions],
    queryFn: () => request<Page<AgentVersion>>(`/api/v1/workspaces/${ws}/agent-versions`, {
      params: { limit: PAGE, offset: offsetVersions },
    }),
  })
  const detail = useQuery({
    queryKey: ['agent-eval', ws, selected],
    queryFn: () => request<AgentEvaluationDetail>(`/api/v1/workspaces/${ws}/agent-evaluations/${selected}`),
    enabled: Boolean(selected),
  })

  const suitesByKey = new Map((suites.data?.items ?? []).map((s) => [s.key, s]))
  const visibleSuiteKey = suiteKey || suites.data?.items[0]?.key || ''
  const visibleSuite = suitesByKey.get(visibleSuiteKey)
  const compatibleAgents = visibleSuite
    ? (agents.data?.items ?? []).filter((a) => a.task_types.includes(visibleSuite.task_type))
    : []
  const activeAgentKey = agentKey && compatibleAgents.some((a) => a.agent_key === agentKey)
    ? agentKey
    : compatibleAgents[0]?.agent_key || ''

  const run = useMutation({
    mutationFn: () => {
      const suite = suitesByKey.get(visibleSuiteKey)
      if (!suite) throw new Error('请选择评测套件')
      return request<AgentEvaluationDetail>(`/api/v1/workspaces/${ws}/agent-evaluations`, {
        method: 'POST',
        body: evaluationCreateBody(activeAgentKey, suite.key),
      })
    },
    onSuccess: (data) => {
      setSelected(data.id)
      setOffset(0)
      void qc.invalidateQueries({ queryKey: ['agent-evals', ws] })
      void qc.invalidateQueries({ queryKey: ['agent-versions', ws] })
    },
  })

  return (
    <div className="space-y-5">
      <Card className="border-gold-400/25 bg-gold-400/5 p-4 text-[12.5px] leading-relaxed text-mist-300">
        <span className="font-medium text-gold-400">离线回归基线，不代表线上模型质量。</span>{' '}
        评测使用固定套件与 mock provider，验证 prompt、输出 schema 与评分 rubric 的确定性；结果不是内容审批，也不改变 Agent 版本。
      </Card>

      <Card className="p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-64">
            <Field label="评测套件">
              <select className={inputClass} value={suiteKey} onChange={(e) => {
                setSuiteKey(e.target.value)
                setAgentKey('')
              }}>
                <option value="">请选择评测套件</option>
                {(suites.data?.items ?? []).map((s) => <option key={s.key} value={s.key}>{s.key}</option>)}
              </select>
            </Field>
          </div>
          <div className="w-52">
            <Field label="Agent">
              <select className={inputClass} value={activeAgentKey} onChange={(e) => setAgentKey(e.target.value)}>
                {!activeAgentKey ? <option value="">{suiteKey ? '该套件没有兼容的 Agent' : '请先选择评测套件'}</option> : null}
                {compatibleAgents.map((a) => <option key={a.agent_key} value={a.agent_key}>{a.name}</option>)}
              </select>
            </Field>
          </div>
          <div className="min-w-48 text-[12px] text-fg-muted">
            {visibleSuite ? (
              <>
                <p>任务类型：{taskTypeLabel(visibleSuite.task_type)}</p>
                <p className="mt-1 font-mono">rubric {visibleSuite.rubric_version}</p>
              </>
            ) : null}
          </div>
          {canRun ? (
            <Button size="sm" loading={run.isPending} disabled={!activeAgentKey} onClick={() => run.mutate()}>
              运行回归评测
            </Button>
          ) : (
            <span className="text-[12px] text-fg-muted">只读：运行评测需要 editor 及以上权限</span>
          )}
        </div>
        {suites.isError ? <ErrorState error={suites.error} onRetry={() => void suites.refetch()} /> : null}
        {agents.isError ? <ErrorState error={agents.error} onRetry={() => void agents.refetch()} /> : null}
        {run.isError ? (
          <p className="mt-3 rounded-md border border-ember-500/30 bg-ember-500/5 px-3 py-2 text-[12.5px] text-ember-400">
            评测未创建：{run.error instanceof Error ? run.error.message : '未知错误'}
          </p>
        ) : null}
        {run.isSuccess ? (
          <p className="mt-3 rounded-md border border-moss-400/30 bg-moss-400/5 px-3 py-2 text-[12.5px] text-moss-400">
            已持久化评测 {EVAL_STATUS_LABELS[run.data.status]}：{run.data.passed_count}/{run.data.case_count} 个用例通过
          </p>
        ) : null}
      </Card>

      <div className="grid gap-5 xl:grid-cols-[1.4fr_1fr]">
        <section className="space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-[17px] text-mist-100">运行记录</h2>
            <span className="text-[12px] text-fg-muted">共 {evals.data?.total ?? 0} 次</span>
          </div>
          {evals.isLoading ? <Skeleton className="h-48" /> : evals.isError ? (
            <ErrorState error={evals.error} onRetry={() => void evals.refetch()} />
          ) : (evals.data?.items.length ?? 0) === 0 ? (
            <Card className="p-6 text-[13px] text-mist-300">还没有评测记录。选择套件和 Agent 后运行一次回归基线。</Card>
          ) : (
            <div className="overflow-hidden rounded-xl border border-ink-700">
              <table className="w-full text-left text-[12.5px]">
                <thead className="bg-ink-900/80 text-[11px] tracking-wider text-fg-muted">
                  <tr><th className="px-3 py-2">Agent / 套件</th><th className="px-3 py-2">状态</th><th className="px-3 py-2">通过</th><th className="px-3 py-2">得分</th><th className="px-3 py-2">时间</th></tr>
                </thead>
                <tbody className="divide-y divide-ink-800">
                  {evals.data?.items.map((e) => (
                    <tr key={e.id} className={cx('cursor-pointer bg-ink-900/30 hover:bg-ink-800/60', selected === e.id && 'bg-ink-800/80')} onClick={() => setSelected(e.id)}>
                      <td className="px-3 py-2.5"><p className="text-mist-100">{agentLabel(e.agent_key)}</p><p className="font-mono text-[11px] text-fg-muted">{e.suite_key}</p></td>
                      <td className="px-3 py-2.5"><StatusPill status={e.status} label={EVAL_STATUS_LABELS[e.status]} /></td>
                      <td className="px-3 py-2.5 text-mist-300">{e.passed_count}/{e.case_count}{e.failed_count ? <span className="ml-1 text-ember-400">· {e.failed_count} 失败</span> : null}</td>
                      <td className="px-3 py-2.5 text-mist-300">{e.average_score == null ? '—' : e.average_score.toFixed(1)}</td>
                      <td className="px-3 py-2.5 text-fg-muted">{formatTime(e.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pager total={evals.data?.total ?? 0} offset={offset} limit={PAGE} onChange={setOffset} />
        </section>

        <section className="space-y-2">
          <h2 className="font-display text-[17px] text-mist-100">{detail.data ? '用例详情' : '不可变版本快照'}</h2>
          {detail.data ? (
            <Card className="p-4">
              <button className="text-[12px] text-ember-400 hover:underline" onClick={() => setSelected(null)}>← 返回版本列表</button>
              <p className="mt-2 text-[13px] text-mist-200">{agentLabel(detail.data.agent_key)} · <span className="font-mono">{detail.data.suite_key}</span></p>
              <p className="mt-1 font-mono text-[11px] text-fg-muted">runner {detail.data.runner} · {detail.data.provider}/{detail.data.model}</p>
              <p className="mt-1 font-mono text-[11px] text-fg-muted">suite {detail.data.suite_sha256.slice(0, 12)} · rubric {detail.data.rubric_version}</p>
              {detail.data.error_message ? <p className="mt-2 text-[12px] text-ember-400">{detail.data.error_message}</p> : null}
              <div className="mt-3 space-y-2">
                {detail.data.case_results.map((c) => (
                  <div key={c.case_key} className="rounded-lg border border-ink-700 bg-ink-950/30 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11.5px] text-mist-200">{c.case_key}</span>
                      <span className={cx('text-[11px]', c.passed ? 'text-moss-400' : 'text-ember-400')}>{c.passed ? '通过' : '未通过'} · {c.score.toFixed(0)}</span>
                    </div>
                    {c.error ? <p className="mt-1 text-[11.5px] text-ember-400">{c.error}</p> : null}
                    {c.checks.map((check) => (
                      <p key={check.check} className={cx('mt-1.5 text-[11.5px]', check.passed ? 'text-fg-muted' : 'text-ember-400')}>
                        {check.passed ? '✓' : '✗'} {check.detail ?? check.check}
                      </p>
                    ))}
                  </div>
                ))}
              </div>
            </Card>
          ) : detail.isLoading ? <Skeleton className="h-48" /> : detail.isError ? (
            <ErrorState error={detail.error} onRetry={() => void detail.refetch()} />
          ) : versions.isLoading ? <Skeleton className="h-48" /> : versions.isError ? (
            <ErrorState error={versions.error} onRetry={() => void versions.refetch()} />
          ) : (versions.data?.items.length ?? 0) === 0 ? (
            <Card className="p-6 text-[13px] text-mist-300">还没有版本快照。首次运行评测会按当前 Agent 合同登记一个不可变版本。</Card>
          ) : (
            <div className="space-y-2">
              {versions.data?.items.map((v) => (
                <Card key={v.id} className="p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[13px] text-mist-100">{agentLabel(v.agent_key)}</span>
                    <span className="font-mono text-[11px] text-fg-muted">{v.version_label}</span>
                  </div>
                  <p className="mt-1 font-mono text-[11px] text-fg-muted">{v.task_type} · {v.source}</p>
                  <p className="mt-1 truncate font-mono text-[11px] text-fg-muted" title={v.fingerprint}>fp {v.fingerprint.slice(0, 16)}</p>
                  <p className="mt-1 text-[11px] text-fg-muted">{formatTime(v.created_at)}</p>
                </Card>
              ))}
              <Pager total={versions.data?.total ?? 0} offset={offsetVersions} limit={PAGE} onChange={setOffsetVersions} />
            </div>
          )}
        </section>
      </div>
    </div>
  )
}

export function Pager({ total, offset, limit, onChange }: { total: number; offset: number; limit: number; onChange: (n: number) => void }) {
  if (total <= limit) return null
  return (
    <div className="flex items-center justify-end gap-2 text-[12px] text-fg-muted">
      <Button size="sm" variant="ghost" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}>上一页</Button>
      <span>{Math.floor(offset / limit) + 1} / {Math.ceil(total / limit)}</span>
      <Button size="sm" variant="ghost" disabled={offset + limit >= total} onClick={() => onChange(offset + limit)}>下一页</Button>
    </div>
  )
}
