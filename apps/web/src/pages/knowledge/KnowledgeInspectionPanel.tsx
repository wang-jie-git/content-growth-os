import { useQuery } from '@tanstack/react-query'
import { request } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import { PROVENANCE_LABELS, type KnowledgeInspection } from '../../lib/knowledge-types'
import { cx } from '../../components/ui/primitives'

const STATUS_TONE: Record<string, string> = {
  resolved: 'text-moss-400',
  manual: 'text-fg-muted',
  stale: 'text-gold-400',
  archived: 'text-gold-400',
  missing: 'text-ember-400',
  wrong_type: 'text-ember-400',
  cross_workspace: 'text-gold-400',
}

/**
 * Evidence only — this panel does not change the item, approve knowledge, or remove it
 * from AI context. Wording must not imply a quality gate (ADR-0017).
 */
export function KnowledgeInspectionPanel({ itemId }: { itemId: string }) {
  const ws = useWorkspaceId()
  const inspection = useQuery({
    queryKey: ['knowledge-inspection', ws, itemId],
    queryFn: () => request<KnowledgeInspection>(`/api/v1/workspaces/${ws}/knowledge/${itemId}/inspection`),
  })

  if (inspection.isLoading) return <p className="text-[11.5px] text-fg-muted">正在检查引用与冲突…</p>
  if (inspection.isError) return <p className="text-[11.5px] text-ember-400">检查失败：{(inspection.error as Error).message}</p>

  const data = inspection.data!
  const hasBroken = data.provenance_summary.broken > 0 || data.provenance_summary.stale > 0
  const hasAttention = hasBroken || data.conflicts.length > 0 || data.provenance_summary.missing_source

  return (
    <section className="mt-3 rounded border border-ink-700 bg-ink-950/40 p-3">
      <div className="flex items-center justify-between">
        <h3 className="font-medium text-mist-100">引用与冲突检查</h3>
        <span className={cx('text-[11px]', hasAttention ? 'text-gold-400' : 'text-moss-400')}>
          {hasAttention ? '需人工查看' : '未发现问题'}
        </span>
      </div>
      <p className="mt-1 text-[11px] text-fg-muted">
        只读检查，不会修改知识、自动批准或自动移出 AI 上下文；结论仅供人工判断。
      </p>

      <div className="mt-2 space-y-1 text-[11.5px]">
        {data.provenance_summary.missing_source ? (
          <p className="text-ember-400">这条非人工经验没有出处 ID，无法追溯来源。</p>
        ) : null}
        {data.provenance.map((p, index) => (
          <div key={`${p.id ?? 'manual'}-${index}`} className="flex items-start justify-between gap-2">
            <span className={cx('shrink-0', STATUS_TONE[p.status] ?? 'text-fg-muted')}>
              {PROVENANCE_LABELS[p.status]}
            </span>
            <span className="min-w-0 break-all text-right text-fg-muted">
              {p.title ? <span className="text-mist-300">{p.title}</span> : null}
              {p.title && p.detail ? ' · ' : null}
              {p.detail}
              {!p.title && !p.detail && p.id ? p.id : null}
            </span>
          </div>
        ))}
        <p className="text-fg-muted">
          可追溯 {data.provenance_summary.resolved}/{data.provenance_summary.total}
          {data.provenance_summary.stale > 0 ? ` · 来源失效 ${data.provenance_summary.stale}` : null}
          {data.provenance_summary.broken > 0 ? ` · 断链 ${data.provenance_summary.broken}` : null}
          <span className="ml-1">· 当前{data.context_eligible ? '会' : '不会'}进入 AI 上下文</span>
        </p>
      </div>

      {data.replacement ? (
        <div className="mt-2 rounded border border-gold-400/30 bg-gold-400/10 px-2 py-1 text-[11.5px] text-gold-400">
          已声明由「{data.replacement.title}」取代。{data.replacement.detail}
        </div>
      ) : null}

      {data.conflicts.length > 0 ? (
        <div className="mt-2 space-y-1">
          {data.conflicts.map((c, index) => (
            <div key={`${c.other_id}-${index}`} className="rounded border border-gold-400/30 bg-gold-400/10 px-2 py-1 text-[11.5px]">
              <p className="text-gold-400">
                与「{c.other_title}」方向相反：本条 {c.mine}；对方 {c.other}
              </p>
              <p className="mt-0.5 text-fg-muted">{c.detail}</p>
            </div>
          ))}
        </div>
      ) : null}
    </section>
  )
}
