import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Card, EmptyState, ErrorState, Skeleton } from '../../components/ui/primitives'
import { request, type CitationSummary, type FeedbackSummary } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import { agentLabel } from '../../lib/labels'
import { Pager } from './EvaluationCenter'
import { AuditChainNotice } from './AuditChainNotice'

const PAGE = 20
const OUTCOME_LABELS: Record<string, string> = {
  accepted: '采纳', rejected: '驳回', edited: '修改后使用', reported: '上报问题', none: '未标注',
}

export function FeedbackSummaryPanel() {
  const ws = useWorkspaceId()
  const [offset, setOffset] = useState(0)
  const [citationOffset, setCitationOffset] = useState(0)
  const q = useQuery({
    queryKey: ['agent-feedback-summary', ws, offset],
    queryFn: () => request<FeedbackSummary>(`/api/v1/workspaces/${ws}/agent-feedback/summary`, { params: { limit: PAGE, offset } }),
  })
  const citationQ = useQuery({
    queryKey: ['agent-citation-summary', ws, citationOffset],
    queryFn: () => request<CitationSummary>(`/api/v1/workspaces/${ws}/agent-citation-feedback/summary`, { params: { limit: PAGE, offset: citationOffset } }),
  })

  return (
    <div className="space-y-4">
      <AuditChainNotice kind="feedback" />
      <Card className="p-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="font-display text-[16px] text-mist-100">引用判断汇总</h2>
            <p className="mt-1 text-[11.5px] text-fg-muted">
              按 Agent / 版本汇总人工对任务快照引用的 used / not_used / uncertain 判断；这是观察性人工证据，不是质量分、因果采纳率或自动优化依据。
            </p>
          </div>
        </div>
        {citationQ.isLoading ? <Skeleton className="mt-3 h-24" /> : citationQ.isError ? (
          <ErrorState error={citationQ.error} onRetry={() => void citationQ.refetch()} />
        ) : (citationQ.data?.items.length ?? 0) === 0 ? (
          <p className="mt-3 text-[12.5px] text-fg-muted">还没有引用判断。可在已结束的 AI 任务详情中对实际展示的引用逐条标注。</p>
        ) : (
          <>
            <div className="mt-3 grid gap-2 md:grid-cols-2">
              {citationQ.data?.items.map((g) => (
                <div key={`${g.agent_key}-${g.agent_version_id ?? 'unversioned'}`} className="rounded-md border border-ink-700 px-3 py-2">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-[13px] text-mist-100">{agentLabel(g.agent_key)}</p>
                      <p className="font-mono text-[10.5px] text-fg-muted">{g.version_label ?? '无版本快照（不计入版本趋势）'}</p>
                    </div>
                    <div className="text-right">
                      <p className="text-[16px] text-mist-100">{g.used_rate == null ? '—' : `${Math.round(g.used_rate * 100)}%`}</p>
                      <p className="text-[10px] text-fg-muted">人工 used 观察值</p>
                    </div>
                  </div>
                  <p className="mt-2 text-[11px] text-fg-muted">
                    共 {g.total} 条 · 采用 {g.used} · 未采用 {g.not_used} · 不确定 {g.uncertain}
                  </p>
                </div>
              ))}
            </div>
            <div className="mt-3">
              <Pager total={citationQ.data?.total ?? 0} offset={citationOffset} limit={PAGE} onChange={setCitationOffset} />
            </div>
          </>
        )}
      </Card>
      <Card className="p-4 text-[12.5px] leading-relaxed text-mist-300">
        有用率是<b className="text-mist-100">观察性人工证据</b>，不是评测得分、通过率或自动晋升依据。无版本快照的旧任务单独计数，不能与特定版本拼成趋势；反馈不会训练模型或修改 prompt。
      </Card>
      {q.isLoading ? <Skeleton className="h-56" /> : q.isError ? (
        <ErrorState error={q.error} onRetry={() => void q.refetch()} />
      ) : (q.data?.items.length ?? 0) === 0 ? (
        <EmptyState title="还没有 Agent 反馈" body="在已结束的 AI 任务详情页提交有用/无用与结果标签后，汇总会出现在这里。" />
      ) : (
        <>
          <div className="grid gap-3 md:grid-cols-2">
            {q.data?.items.map((g) => (
              <Card key={`${g.agent_key}-${g.agent_version_id ?? 'unversioned'}`} className="p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-[14px] text-mist-100">{agentLabel(g.agent_key)}</p>
                    <p className="mt-0.5 font-mono text-[11px] text-fg-muted">
                      {g.version_label ?? '无版本快照（不计入版本趋势）'}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="text-[18px] text-mist-100">{g.useful_rate == null ? '—' : `${Math.round(g.useful_rate * 100)}%`}</p>
                    <p className="text-[10.5px] text-fg-muted">有用率（观察）</p>
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap gap-2 text-[11.5px]">
                  <span className="rounded border border-ink-600 px-2 py-0.5 text-mist-300">共 {g.total} 条</span>
                  <span className="rounded border border-moss-400/30 px-2 py-0.5 text-moss-400">有用 {g.useful_count}</span>
                  <span className="rounded border border-ember-500/30 px-2 py-0.5 text-ember-400">无用 {g.not_useful_count}</span>
                </div>
                {g.outcomes.length ? (
                  <div className="mt-3">
                    <p className="text-[10.5px] uppercase tracking-wider text-fg-muted">结果分布</p>
                    <div className="mt-1 flex flex-wrap gap-1.5">
                      {g.outcomes.map((o) => <span key={o.outcome} className="rounded bg-ink-800 px-2 py-0.5 text-[11px] text-mist-300">{OUTCOME_LABELS[o.outcome] ?? o.outcome} · {o.count}</span>)}
                    </div>
                  </div>
                ) : null}
                {g.tags.length ? (
                  <div className="mt-3">
                    <p className="text-[10.5px] uppercase tracking-wider text-fg-muted">标签</p>
                    <div className="mt-1 flex flex-wrap gap-1.5">
                      {g.tags.map((t) => <span key={t.tag} className="rounded border border-ink-600 px-2 py-0.5 font-mono text-[10.5px] text-mist-300">{t.tag} · {t.count}</span>)}
                    </div>
                  </div>
                ) : null}
              </Card>
            ))}
          </div>
          <Pager total={q.data?.total ?? 0} offset={offset} limit={PAGE} onChange={setOffset} />
        </>
      )}
    </div>
  )
}
