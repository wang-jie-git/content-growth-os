import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Card, EmptyState, ErrorState, Skeleton, StatusPill } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import { CONTENT_STATUS_LABELS, CONTENT_STATUS_TONE, type Content } from '../../lib/content-types'
import { contentTypeLabel, platformLabel } from '../../lib/labels'

const FILTERS = ['all', 'draft', 'ready', 'in_production', 'review', 'approved', 'published'] as const

export function ContentListPage() {
  const ws = useWorkspaceId()
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('all')
  const contents = useQuery({
    queryKey: ['contents', ws],
    // 状态筛选在前端完成：先取完整列表，避免只对前 20 条做筛选。
    queryFn: () => request<Page<Content>>(`/api/v1/workspaces/${ws}/contents?limit=100`),
  })

  const items = (contents.data?.items ?? []).filter((c) => filter === 'all' || c.status === filter)

  return (
    <div className="mx-auto max-w-5xl px-8 py-10">
      <header className="mb-6">
        <h1 className="mt-1 font-display text-[28px] text-mist-100">内容创作</h1>
        <p className="mt-1 text-[13px] text-mist-300">从选题来的内容都在这里。每一版脚本都会保存，旧版本永远能翻回去。</p>
      </header>

      <div className="mb-4 flex flex-wrap items-center gap-2 text-[12.5px]">
        {FILTERS.map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={cx(
              'rounded-full border px-3 py-1',
              filter === f ? 'border-ember-500/50 text-mist-100' : 'border-ink-700 text-fg-muted hover:text-mist-300',
            )}
          >
            {f === 'all' ? '全部' : CONTENT_STATUS_LABELS[f] ?? f}
          </button>
        ))}
      </div>

      {contents.isLoading ? (
        <Skeleton className="h-32" />
      ) : contents.isError ? (
        <ErrorState error={contents.error} />
      ) : items.length === 0 ? (
        <EmptyState
          title="还没有内容"
          body="去项目里选中一条选题，点「转为内容」，脚本就从那里开始。"
          action={<Link to="/projects" className="text-[13px] text-ember-400 hover:underline">去内容项目 →</Link>}
        />
      ) : (
        <div className="space-y-2">
          {items.map((c) => (
            <Link key={c.id} to={`/contents/${c.id}`}>
              <Card className="flex items-center justify-between p-4 transition-colors hover:border-ink-500">
                <div>
                  <p className="text-[14px] text-mist-100">{c.title}</p>
                  <p className="mt-0.5 text-[11.5px] text-fg-muted">
                    {contentTypeLabel(c.content_type)} · {platformLabel(c.platform)} · {new Date(c.created_at).toLocaleDateString('zh-CN')}
                  </p>
                </div>
                <StatusPill status={CONTENT_STATUS_TONE[c.status] ?? 'queued'} label={CONTENT_STATUS_LABELS[c.status] ?? c.status} />
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
