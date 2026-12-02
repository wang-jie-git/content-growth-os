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
  type RegressionComparison,
} from '../../lib/api-client'
import { useAuth } from '../../lib/auth'
import { agentLabel, taskTypeLabel } from '../../lib/labels'
import { evalTrendSegments, evaluationCreateBody, groupEvalSuites, regressionCaseStatusLabel, regressionStatusLabel, regressionSummaryText } from '../../lib/agent-console'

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
  const [comparisonBase, setComparisonBase] = useState<string | null>(null)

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
  const compare = useQuery({
    queryKey: ['agent-eval-compare', ws, comparisonBase, selected],
    queryFn: () => request<RegressionComparison>(
      `/api/v1/workspaces/${ws}/agent-evaluations/${comparisonBase}/compare/${selected}`,
    ),
    enabled: Boolean(comparisonBase && selected && comparisonBase !== selected),
  })
  const detail = useQuery({
    queryKey: ['agent-eval', ws, selected],
    queryFn: () => request<AgentEvaluationDetail>(`/api/v1/workspaces/${ws}/agent-evaluations/${selected}`),
    enabled: Boolean(selected),
  })

  const suitesByKey = new Map((suites.data?.items ?? []).map((s) => [s.key, s]))
  const suiteGroups = groupEvalSuites(suites.data?.items ?? [])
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
        body: evaluationCreateBody(activeAgentKey, suite),
      })
    },
    onSuccess: (data) => {
      setSelected(data.id)
      setComparisonBase(null)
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
                {suiteGroups.map((group) => (
                  <optgroup key={group.label} label={group.label}>
                    {group.suites.map((s) => <option key={s.key} value={s.key}>{s.key}</option>)}
                  </optgroup>
                ))}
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
                  <tr><th className="px-3 py-2">Agent / 套件</th><th className="px-3 py-2">状态</th><th className="px-3 py-2">通过</th><th className="px-3 py-2">得分</th><th className="px-3 py-2">时间</th><th className="px-3 py-2">比较</th></tr>
                </thead>
                <tbody className="divide-y divide-ink-800">
                  {evals.data?.items.map((e) => (
                    <tr key={e.id} className={cx('cursor-pointer bg-ink-900/30 hover:bg-ink-800/60', selected === e.id && 'bg-ink-800/80')} onClick={() => { setSelected(e.id); setComparisonBase(null) }}>
                      <td className="px-3 py-2.5"><p className="text-mist-100">{agentLabel(e.agent_key)}</p><p className="font-mono text-[11px] text-fg-muted">{e.suite_key}</p></td>
                      <td className="px-3 py-2.5"><StatusPill status={e.status} label={EVAL_STATUS_LABELS[e.status]} /></td>
                      <td className="px-3 py-2.5 text-mist-300">{e.passed_count}/{e.case_count}{e.failed_count ? <span className="ml-1 text-ember-400">· {e.failed_count} 失败</span> : null}</td>
                      <td className="px-3 py-2.5 text-mist-300">{e.average_score == null ? '—' : e.average_score.toFixed(1)}</td>
                      <td className="px-3 py-2.5 text-fg-muted">{formatTime(e.created_at)}</td>
                      <td className="px-3 py-2.5">
                        {e.status === 'succeeded' ? (
                          <button
                            className="text-[11.5px] text-ember-400 hover:underline"
                            onClick={(event) => { event.stopPropagation(); setComparisonBase(e.id) }}
                          >
                            设为基线
                          </button>
                        ) : <span className="text-[11.5px] text-fg-muted">—</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pager total={evals.data?.total ?? 0} offset={offset} limit={PAGE} onChange={setOffset} />
        </section>

        <section className="space-y-2">
          <h2 className="font-display text-[17px] text-mist-100">{comparisonBase ? '跨版本回归证据' : detail.data ? '用例详情' : '不可变版本快照'}</h2>
          {comparisonBase ? (
            <RegressionPanel
              ws={ws}
              baselineId={comparisonBase}
              candidateId={selected}
              onCandidate={setSelected}
              onClose={() => { setComparisonBase(null); setSelected(null) }}
              comparison={compare.data}
              loading={compare.isLoading}
              error={compare.isError ? compare.error : null}
              onRetry={() => void compare.refetch()}
            />
          ) : detail.data ? (
            <Card className="p-4">
              <button className="text-[12px] text-ember-400 hover:underline" onClick={() => { setSelected(null); setComparisonBase(null) }}>← 返回版本列表</button>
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

function RegressionPanel({
  ws,
  baselineId,
  candidateId,
  onCandidate,
  onClose,
  comparison,
  loading,
  error,
  onRetry,
}: {
  ws: string
  baselineId: string
  candidateId: string | null
  onCandidate: (id: string) => void
  onClose: () => void
  comparison: RegressionComparison | undefined
  loading: boolean
  error: unknown
  onRetry: () => void
}) {
  const candidates = useQuery({
    queryKey: ['agent-evals', ws, 'regression-candidates'],
    queryFn: () => request<Page<AgentEvaluation>>(`/api/v1/workspaces/${ws}/agent-evaluations`, { params: { limit: 100 } }),
  })
  const baseline = candidates.data?.items.find((item) => item.id === baselineId)
  const comparableRows = (candidates.data?.items ?? []).filter((item) =>
    item.status === 'succeeded' &&
    item.agent_key === baseline?.agent_key &&
    item.task_type === baseline?.task_type &&
    item.suite_key === baseline?.suite_key &&
    item.suite_sha256 === baseline?.suite_sha256 &&
    item.rubric_version === baseline?.rubric_version &&
    item.runner === baseline?.runner &&
    item.provider === baseline?.provider &&
    item.model === baseline?.model,
  )
  const comparable = comparableRows.filter((item) => item.id !== baselineId && item.agent_version_id !== baseline?.agent_version_id)
  const trendPoints = evalTrendSegments(comparableRows.map((item) => ({
    evaluation_id: item.id,
    agent_version_id: item.agent_version_id,
    version_label: null,
    finished_at: item.finished_at,
    created_at: item.created_at,
    passed_count: item.passed_count,
    failed_count: item.failed_count,
    case_count: item.case_count,
    average_score: item.average_score,
  })))

  return (
    <Card className="space-y-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button className="text-[12px] text-ember-400 hover:underline" onClick={onClose}>← 返回评测列表</button>
        <span className="text-[11.5px] text-fg-muted">只读回归证据 · 不阻断发布 · 不晋升版本</span>
      </div>
      <div>
        <Field label="作为对照的已完成评测（须同 Agent、同套件、同 rubric、不同版本）">
          <select className={inputClass} value={candidateId ?? ''} onChange={(event) => onCandidate(event.target.value)}>
            <option value="">{candidates.isLoading ? '加载中…' : comparable.length ? '请选择对照评测' : '没有可比较的对照评测'}</option>
            {comparable.map((item) => (
              <option key={item.id} value={item.id}>
                {formatTime(item.created_at)} · {item.passed_count}/{item.case_count} · {item.agent_version_id.slice(0, 8)}
              </option>
            ))}
          </select>
        </Field>
      </div>
      {candidates.isError ? <ErrorState error={candidates.error} onRetry={() => void candidates.refetch()} /> : null}
      {trendPoints.length > 0 ? (
        <div className="rounded-lg border border-ink-700 bg-ink-900/40 p-3">
          <p className="text-[12px] text-fg-muted">跨版本趋势时间线（只读离线回归证据，不阻断发布）</p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            {trendPoints.map((segment, index) => (
              <div key={`${segment.baseline_id}-${segment.candidate_id}`} className="flex items-center gap-2">
                {index === 0 ? (
                  <span className="rounded border border-ink-700 px-2 py-1 font-mono text-[11px] text-mist-300">
                    {segment.baseline_id.slice(0, 8)}
                  </span>
                ) : null}
                <span className="text-[11px] text-gold-400">→</span>
                <button
                  className="rounded border border-ink-700 px-2 py-1 font-mono text-[11px] text-mist-200 hover:border-gold-400/40"
                  onClick={() => onCandidate(segment.candidate_id)}
                >
                  {segment.candidate_id.slice(0, 8)}
                </button>
              </div>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-fg-muted">同一版本的重复运行只作为复现点，不进入跨版本比较。</p>
        </div>
      ) : null}
      {!baseline || candidates.isLoading ? (
        <Skeleton className="h-24" />
      ) : !candidateId ? (
        <p className="text-[12.5px] text-fg-muted">
          先为同一 Agent 创建两个不同版本的已完成评测，或选择一条符合条件的记录。同一版本重复运行、不同套件或失败记录不能比较。
        </p>
      ) : loading ? <Skeleton className="h-48" /> : error ? (
        <ErrorState error={error} onRetry={onRetry} />
      ) : comparison ? (
        <div className="space-y-3">
          <div className={cx(
            'rounded-lg border px-3 py-2 text-[12.5px]',
            comparison.status === 'regressed'
              ? 'border-ember-500/35 bg-ember-500/5 text-ember-400'
              : comparison.status === 'changed'
                ? 'border-gold-400/30 bg-gold-400/5 text-gold-400'
                : 'border-moss-400/30 bg-moss-400/5 text-moss-400',
          )}>
            <p className="font-medium">{regressionStatusLabel(comparison.status)}</p>
            <p className="mt-1">{regressionSummaryText(comparison)}</p>
          </div>
          <div className="grid gap-2 text-[12px] text-mist-300 sm:grid-cols-2">
            <p className="font-mono">基线版本 fp {comparison.baseline.fingerprint.slice(0, 12)}</p>
            <p className="font-mono">对照版本 fp {comparison.candidate.fingerprint.slice(0, 12)}</p>
            <p>通过 {comparison.baseline.passed_count} → {comparison.candidate.passed_count}（{comparison.passed_delta >= 0 ? '+' : ''}{comparison.passed_delta}）</p>
            <p>平均分 {comparison.baseline.average_score ?? '—'} → {comparison.candidate.average_score ?? '—'}{comparison.average_score_delta == null ? '' : `（${comparison.average_score_delta >= 0 ? '+' : ''}${comparison.average_score_delta}）`}</p>
          </div>
          <p className="font-mono text-[11px] text-fg-muted">suite {comparison.suite_sha256.slice(0, 12)} · rubric {comparison.rubric_version}</p>
          <div className="space-y-2">
            {comparison.cases.map((item) => (
              <div key={item.case_key} className={cx(
                'rounded-lg border p-3',
                item.status === 'regressed' ? 'border-ember-500/35' : 'border-ink-700',
              )}>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[11.5px] text-mist-200">{item.case_key}</span>
                  <span className={cx('text-[11px]', item.status === 'regressed' ? 'text-ember-400' : item.status === 'improved' ? 'text-moss-400' : 'text-fg-muted')}>
                    {regressionCaseStatusLabel(item.status)}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-fg-muted">
                  得分 {item.baseline_score ?? '—'} → {item.candidate_score ?? '—'}
                </p>
                {item.checks.map((check) => (
                  <p key={check.check} className="mt-1 text-[11.5px] text-fg-muted">
                    <span className={check.candidate_status === 'failed' && check.baseline_status === 'passed' ? 'text-ember-400' : ''}>
                      {check.check}
                    </span>
                    {' · '}{check.baseline_status ?? '—'} → {check.candidate_status ?? '—'}
                  </p>
                ))}
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </Card>
  )
}
