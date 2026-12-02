import { useQuery } from '@tanstack/react-query'
import { Card, EmptyState, ErrorState, Skeleton, StatusPill, formatTime } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type AgentEvaluation, type AgentSkillBinding, type Page } from '../../lib/api-client'
import { agentLabel, taskTypeLabel } from '../../lib/labels'
import { regressionGateStatusLabel, regressionGateSummary, type AiRegressionGate } from '../../lib/ai-regression-gate'
import { comparableEvaluations, evidenceChainSummary } from '../../lib/evidence-chain'

export function EvidenceChainPanel({ ws }: { ws: string }) {
  const evals = useQuery({
    queryKey: ['agent-evals', ws, 'evidence-chain'],
    queryFn: () => request<Page<AgentEvaluation>>(`/api/v1/workspaces/${ws}/agent-evaluations`, {
      params: { limit: 5, status: 'succeeded' },
    }),
  })
  const gate = useQuery({
    queryKey: ['ai-regression-gate', ws],
    queryFn: () => request<AiRegressionGate>(`/api/v1/workspaces/${ws}/ai-settings/regression-gate`),
  })
  const bindings = useQuery({
    queryKey: ['agent-skill-bindings', ws, 'evidence-chain'],
    queryFn: () => request<Page<AgentSkillBinding>>(`/api/v1/workspaces/${ws}/agent-skill-bindings`, {
      params: { limit: 100 },
    }),
    select: (page) => ({ ...page, items: page.items.filter((b) => b.enabled).slice(0, 5) }),
  })

  const isLoading = evals.isLoading || gate.isLoading || bindings.isLoading
  const isError = evals.isError || gate.isError || bindings.isError

  return (
    <Card className="border-gold-400/20 bg-ink-900/40 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-display text-[17px] text-mist-100">AI 证据链总览 · 只读</h2>
          <p className="mt-1 max-w-3xl text-[12.5px] leading-relaxed text-mist-300">
            把当前工作区最近的离线评测、回归门禁配置与 Skill 绑定放在一起查看。这里只汇总已有真实记录；回归门禁只作用于 Skill 绑定启用，不拦截内容任务、不是部署门禁，也不代表线上模型质量。
          </p>
        </div>
        <StatusPill status="read_only" label="只读" />
      </div>

      {isLoading ? (
        <div className="mt-4 grid gap-3 md:grid-cols-3">
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
        </div>
      ) : isError ? (
        <div className="mt-4 space-y-2">
          {evals.isError ? <ErrorState error={evals.error} onRetry={() => void evals.refetch()} /> : null}
          {gate.isError ? <ErrorState error={gate.error} onRetry={() => void gate.refetch()} /> : null}
          {bindings.isError ? <ErrorState error={bindings.error} onRetry={() => void bindings.refetch()} /> : null}
        </div>
      ) : (
        <div className="mt-4 grid gap-3 lg:grid-cols-3">
          <section className="rounded-xl border border-ink-700 bg-ink-950/30 p-3">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-[13px] text-mist-100">最近离线评测</h3>
              <span className="font-mono text-[11px] text-fg-muted">最近 {evals.data?.items.length ?? 0} 条</span>
            </div>
            {(evals.data?.items.length ?? 0) === 0 ? (
              <div className="mt-3"><EmptyState title="暂无已通过评测" body="先在评测中心运行固定离线套件。" /></div>
            ) : (
              <ul className="mt-2 space-y-2">
                {evals.data?.items.map((e) => (
                  <li key={e.id} className="rounded-lg border border-ink-800 bg-ink-900/40 p-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[12.5px] text-mist-100">{agentLabel(e.agent_key)}</span>
                      <span className="font-mono text-[10.5px] text-fg-muted">{e.id.slice(0, 8)}</span>
                    </div>
                    <p className="mt-1 font-mono text-[10.5px] text-fg-muted">
                      {e.suite_key} · {taskTypeLabel(e.task_type)} · {e.passed_count}/{e.case_count} 通过
                    </p>
                    <p className="mt-1 text-[10.5px] text-fg-muted">{formatTime(e.created_at)} · {e.runner}/{e.provider}</p>
                    <p className="mt-1 text-[10.5px] text-fg-muted">{evidenceChainSummary(comparableEvaluations(e, evals.data?.items ?? []).length)}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="rounded-xl border border-ink-700 bg-ink-950/30 p-3">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-[13px] text-mist-100">回归门禁配置</h3>
              <span className={cx('text-[11px]', gate.data?.enabled ? 'text-moss-400' : 'text-fg-muted')}>
                {gate.data?.enabled ? '已启用' : '未启用'}
              </span>
            </div>
            <p className="mt-2 text-[12px] leading-relaxed text-mist-300">
              {regressionGateSummary(gate.data)}
            </p>
            <div className="mt-3 rounded-lg border border-ink-800 bg-ink-900/40 p-2.5 text-[11.5px] text-fg-muted">
              <p>状态：{regressionGateStatusLabel(gate.data?.last_status)}</p>
              <p className="mt-1">范围：仅 Skill 绑定启用</p>
              <p className="mt-1">不拦截内容任务 · 不是部署门禁 · 不自动晋升</p>
            </div>
          </section>

          <section className="rounded-xl border border-ink-700 bg-ink-950/30 p-3">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-[13px] text-mist-100">已启用 Skill 绑定</h3>
              <span className="font-mono text-[11px] text-fg-muted">最近 {bindings.data?.items.length ?? 0} 条</span>
            </div>
            {(bindings.data?.items.length ?? 0) === 0 ? (
              <div className="mt-3"><EmptyState title="暂无已启用绑定" body="Skill 库中的绑定状态会在这里汇总。" /></div>
            ) : (
              <ul className="mt-2 space-y-2">
                {bindings.data?.items.map((b) => (
                  <li key={b.id} className="rounded-lg border border-ink-800 bg-ink-900/40 p-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[12.5px] text-mist-100">{agentLabel(b.agent_key)}</span>
                      <span className="rounded border border-moss-400/30 px-1.5 py-0.5 text-[10.5px] text-moss-400">已启用</span>
                    </div>
                    <p className="mt-1 font-mono text-[10.5px] text-fg-muted">{b.skill_key} · v{b.skill_version}</p>
                    <p className="mt-1 font-mono text-[10.5px] text-fg-muted">{b.skill_content_sha256.slice(0, 10)}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </Card>
  )
}
