import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Card, ErrorState, Skeleton } from '../../components/ui/primitives'
import { request } from '../../lib/api-client'
import { formatCost, formatLatency, type UsageSummary } from '../../lib/ai-usage'
import { agentLabel } from '../../lib/labels'
import { AuditChainNotice } from './AuditChainNotice'

export function UsagePanel({ ws }: { ws: string }) {
  const [groupBy, setGroupBy] = useState<'model' | 'agent'>('model')
  const [days, setDays] = useState(30)
  const usage = useQuery({
    queryKey: ['ai-usage', ws, groupBy, days],
    queryFn: () => request<UsageSummary>(`/api/v1/workspaces/${ws}/ai-usage`, { params: { group_by: groupBy, days } }),
  })

  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-end justify-between gap-3 p-4">
        <div>
          <h2 className="font-display text-lg text-mist-100">用量与成本归因</h2>
          <p className="mt-1 text-[12px] text-fg-muted">
            只统计实际调用记录；未配置价格的模型显示为「未计价」，不会被当成 $0。
          </p>
        </div>
        <div className="flex items-center gap-2 text-[12.5px]">
          <div className="flex rounded-md border border-ink-700 p-0.5">
            {(['model', 'agent'] as const).map((key) => (
              <button
                key={key}
                onClick={() => setGroupBy(key)}
                className={groupBy === key ? 'rounded bg-ink-700 px-2.5 py-1 text-mist-100' : 'px-2.5 py-1 text-fg-muted'}
              >
                {key === 'model' ? '按模型' : '按 Agent'}
              </button>
            ))}
          </div>
          <select
            className="rounded-md border border-ink-700 bg-ink-900 px-2 py-1.5 text-mist-200"
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
          >
            {[7, 30, 90].map((d) => (
              <option key={d} value={d}>
                近 {d} 天
              </option>
            ))}
          </select>
        </div>
      </Card>

      <AuditChainNotice kind="usage" />
      {usage.isLoading ? (
        <Skeleton className="h-40" />
      ) : usage.isError ? (
        <ErrorState error={usage.error} onRetry={() => void usage.refetch()} />
      ) : !usage.data ? null : (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            <Metric label="调用次数" value={usage.data.total.calls.toLocaleString()} />
            <Metric label="总 tokens" value={usage.data.total.total_tokens.toLocaleString()} />
            <Metric label="估算成本" value={formatCost(usage.data)} />
          </div>
          <Card className="overflow-hidden p-0">
            {usage.data.buckets.length === 0 ? (
              <p className="p-6 text-center text-[13px] text-fg-muted">所选时间范围内还没有模型调用记录。</p>
            ) : (
              <table className="w-full text-left text-[13px]">
                <thead className="bg-ink-900/80 text-[11.5px] uppercase tracking-wider text-fg-muted">
                  <tr>
                    <th className="px-4 py-2.5">{groupBy === 'model' ? '模型' : 'Agent'}</th>
                    <th className="px-4 py-2.5">调用</th>
                    <th className="px-4 py-2.5">tokens</th>
                    <th className="px-4 py-2.5">成本</th>
                    <th className="px-4 py-2.5">未计价</th>
                    <th className="px-4 py-2.5">平均延迟</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-800">
                  {usage.data.buckets.map((b) => (
                    <tr key={b.key} className="bg-ink-900/30">
                      <td className="px-4 py-2.5 text-mist-100">{groupBy === 'agent' ? agentLabel(b.key) : b.key}</td>
                      <td className="px-4 py-2.5 text-mist-300">{b.calls}</td>
                      <td className="px-4 py-2.5 text-mist-300">{b.total_tokens.toLocaleString()}</td>
                      <td className="px-4 py-2.5 text-mist-300">
                        {b.unpriced_calls === b.calls ? '未计价' : `$${b.cost_usd.toFixed(4)}${b.unpriced_calls ? '（部分）' : ''}`}
                      </td>
                      <td className="px-4 py-2.5 text-mist-300">{b.unpriced_calls || '—'}</td>
                      <td className="px-4 py-2.5 text-mist-300">{formatLatency(b.avg_latency_ms)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
          {!usage.data.cost_complete && usage.data.total.calls > 0 ? (
            <p className="text-[12px] text-fg-muted">
              成本不完整：{usage.data.total.unpriced_calls} / {usage.data.total.calls} 次调用没有配置价格。
              这是观察值，不是供应商账单，也未用于自动限流。
            </p>
          ) : null}
        </>
      )}
    </div>
  )
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <Card className="p-4">
      <p className="text-[11.5px] uppercase tracking-wider text-fg-muted">{label}</p>
      <p className="mt-2 font-display text-xl text-mist-100">{value}</p>
    </Card>
  )
}
