import { useQuery } from '@tanstack/react-query'
import { Card, ErrorState, Skeleton, formatTime } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type AgentCard, type AgentEvaluation, type CitationSummary, type FeedbackSummary, type Page } from '../../lib/api-client'
import type { UsageSummary } from '../../lib/ai-usage'
import { agentLabel, taskTypeLabel } from '../../lib/labels'
import { buildAgentCoverage, coverageHint, coverageLabel, isSystemAgent } from '../../lib/agent-coverage'
import { AuditChainNotice } from './AuditChainNotice'

export function AgentCoverageMatrix({ ws }: { ws: string }) {
  const agents = useQuery({
    queryKey: ['agents', ws],
    queryFn: () => request<Page<AgentCard>>(`/api/v1/workspaces/${ws}/agents`),
  })
  const evals = useQuery({
    queryKey: ['agent-evals', ws, 'coverage'],
    queryFn: () => request<Page<AgentEvaluation>>(`/api/v1/workspaces/${ws}/agent-evaluations`, { params: { limit: 100 } }),
  })
  const feedback = useQuery({
    queryKey: ['agent-feedback-summary', ws, 'coverage'],
    queryFn: () => request<FeedbackSummary>(`/api/v1/workspaces/${ws}/agent-feedback/summary`, { params: { limit: 100 } }),
  })
  const citations = useQuery({
    queryKey: ['agent-citation-summary', ws, 'coverage'],
    queryFn: () => request<CitationSummary>(`/api/v1/workspaces/${ws}/agent-citation-feedback/summary`, { params: { limit: 100 } }),
  })
  const usage = useQuery({
    queryKey: ['ai-usage', ws, 'agent', 30],
    queryFn: () => request<UsageSummary>(`/api/v1/workspaces/${ws}/ai-usage`, { params: { group_by: 'agent', days: 30 } }),
  })

  const isLoading = agents.isLoading || evals.isLoading || feedback.isLoading || citations.isLoading || usage.isLoading
  const isError = agents.isError || evals.isError || feedback.isError || citations.isError || usage.isError
  const rows = buildAgentCoverage(agents.data, evals.data, feedback.data, citations.data, usage.data)
  const businessCount = rows.filter((row) => !isSystemAgent(row.agent.agent_key)).length
  const systemCount = rows.length - businessCount
  const calibratedCount = rows.filter((row) => row.evidenceLevel === 'calibrated').length

  return (
    <div className="space-y-4">
      <Card className="p-4">
        <h2 className="font-display text-[17px] text-mist-100">Agent 覆盖矩阵 · 只读</h2>
        <p className="mt-1 text-[12.5px] leading-relaxed text-mist-300">
          当前注册表共 {rows.length} 个 key：{businessCount} 个业务角色、{systemCount} 个系统/解析 key。
          其中 {calibratedCount} 个有成功离线基线。离线基线只验证固定套件，不代表 live-model 质量或业务校准完成。
        </p>
      </Card>
      <AuditChainNotice kind="feedback" />

      {isLoading ? (
        <Skeleton className="h-64" />
      ) : isError ? (
        <div className="space-y-2">
          {agents.isError ? <ErrorState error={agents.error} onRetry={() => void agents.refetch()} /> : null}
          {evals.isError ? <ErrorState error={evals.error} onRetry={() => void evals.refetch()} /> : null}
          {feedback.isError ? <ErrorState error={feedback.error} onRetry={() => void feedback.refetch()} /> : null}
          {citations.isError ? <ErrorState error={citations.error} onRetry={() => void citations.refetch()} /> : null}
          {usage.isError ? <ErrorState error={usage.error} onRetry={() => void usage.refetch()} /> : null}
        </div>
      ) : (
        <Card className="overflow-hidden p-0">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[980px] text-left text-[12.5px]">
              <thead className="bg-ink-900/80 text-[11px] uppercase tracking-wider text-fg-muted">
                <tr>
                  <th className="px-3 py-2.5">Agent</th>
                  <th className="px-3 py-2.5">类型</th>
                  <th className="px-3 py-2.5">任务</th>
                  <th className="px-3 py-2.5">启用</th>
                  <th className="px-3 py-2.5">证据层级</th>
                  <th className="px-3 py-2.5">离线评测</th>
                  <th className="px-3 py-2.5">反馈</th>
                  <th className="px-3 py-2.5">引用判断</th>
                  <th className="px-3 py-2.5">近 30 天调用</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-800">
                {rows.map((row) => (
                  <tr key={row.agent.agent_key} className="bg-ink-900/30">
                    <td className="px-3 py-2.5">
                      <p className="text-mist-100">{agentLabel(row.agent.agent_key)}</p>
                      <p className="font-mono text-[10.5px] text-fg-muted">{row.agent.agent_key}</p>
                    </td>
                    <td className="px-3 py-2.5 text-mist-300">{isSystemAgent(row.agent.agent_key) ? '系统 / 解析' : '业务角色'}</td>
                    <td className="px-3 py-2.5 text-mist-300">{row.agent.task_types.map((t) => taskTypeLabel(t)).join('、') || '—'}</td>
                    <td className="px-3 py-2.5 text-mist-300">{row.agent.enabled ? '是' : '否'}</td>
                    <td className="px-3 py-2.5">
                      <span className={cx(
                        'rounded border px-2 py-0.5 text-[11px]',
                        row.evidenceLevel === 'calibrated'
                          ? 'border-moss-400/30 text-moss-400'
                          : row.evidenceLevel === 'observed'
                            ? 'border-gold-400/30 text-gold-400'
                            : 'border-ink-700 text-fg-muted',
                      )}>
                        {coverageLabel(row.evidenceLevel)}
                      </span>
                      <p className="mt-1 text-[10.5px] text-fg-muted">{coverageHint(row.evidenceLevel)}</p>
                    </td>
                    <td className="px-3 py-2.5 text-mist-300">
                      {row.evaluationCount ? (
                        <>
                          <span>{row.evaluationCount} 次成功</span>
                          {row.lastEvaluationAt ? <p className="text-[10.5px] text-fg-muted">{formatTime(row.lastEvaluationAt)}</p> : null}
                        </>
                      ) : '—'}
                    </td>
                    <td className="px-3 py-2.5 text-mist-300">{row.feedbackCount || '—'}</td>
                    <td className="px-3 py-2.5 text-mist-300">{row.citationCount || '—'}</td>
                    <td className="px-3 py-2.5 text-mist-300">{row.usageCalls || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}
