import { formatTime } from '../../components/ui/primitives'
import type { ReactNode } from 'react'
import type { MemoryCitation, MemoryCitationView } from './memory-citations'

const RETRIEVAL_LABELS: Record<string, string> = {
  lexical: '字面检索',
  hybrid: '有界混合检索',
  lexical_semantic_unavailable: '字面检索（语义重排不可用）',
}

function retrievalLabel(value: string | undefined): string {
  return value ? RETRIEVAL_LABELS[value] ?? value : '未记录'
}

const text = (value: unknown) => (typeof value === 'string' && value ? value : '—')

export function MemoryCitations({ summary, children }: { summary: MemoryCitationView; children?: (item: MemoryCitation) => ReactNode }) {
  const shown = summary.items.length
  const omitted = summary.truncated ? '另有若干条因检索窗口上限未带入（数量未统计）' : `另有 ${summary.not_included ?? 0} 条未带入`
  return (
    <div className="mt-3 rounded-lg border border-ink-700 bg-ink-950/40 p-3">
      <p className="text-[12px] text-mist-200">
        来源引用 {shown} 条，{omitted}
      </p>
      <p className="mt-1 text-[11.5px] text-fg-muted">
        以下知识/持久记忆已提供给模型，检索为有界检索；是否进入模型上下文可核验，但不代表模型实际采纳或遵循。
      </p>
      <p className="mt-1 text-[11.5px] text-fg-muted">
        检索模式：{retrievalLabel(summary.retrieval)}
      </p>
      {summary.ranking_query ? <p className="mt-1 text-[11.5px] text-fg-muted">排序关键词：{summary.ranking_query}</p> : null}
      <ul className="mt-2 space-y-2">
        {summary.items.map((item, index) => (
          <li key={text(item.id) === '—' ? index : text(item.id)} className="rounded-md border border-ink-800 px-2.5 py-2">
            <p className="text-[12.5px] text-mist-100">{text(item.title)}</p>
            <p className="mt-0.5 text-[11px] text-fg-muted">
              {text(item.scope_type)} · {text(item.memory_type)} · 置信度 {text(item.confidence)} · 来源{' '}
              {text(item.source_type)}
            </p>
            <p className="mt-0.5 text-[11px] text-fg-muted">
              批准 {item.approved_at ? formatTime(String(item.approved_at)) : '—'} · 有效期{' '}
              {item.expires_at ? formatTime(String(item.expires_at)) : '长期'}
            </p>
            {children?.(item) ?? null}
          </li>
        ))}
      </ul>
    </div>
  )
}
