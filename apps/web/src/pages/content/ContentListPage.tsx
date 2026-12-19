import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, EmptyState, ErrorState, Skeleton, StatusPill } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import { CONTENT_STATUS_LABELS, CONTENT_STATUS_TONE, type Content } from '../../lib/content-types'
import { contentTypeLabel, platformLabel } from '../../lib/labels'
import { indexByObject, useStaleMarks } from '../../lib/staleness'
import { StaleBadge } from '../../components/StaleNotice'

const FILTERS = ['all', 'draft', 'ready', 'production_ready', 'in_production', 'review', 'revision_requested', 'approved', 'scheduled', 'published', 'analyzed', 'archived'] as const

export function ContentListPage() {
  const ws = useWorkspaceId()
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('all')
  const [offset, setOffset] = useState(0)
  const pageSize = 20
  const contents = useQuery({
    queryKey: ['contents', ws, filter, offset],
    // 状态过滤必须在服务端完成：前端过滤会让 total 和翻页都只覆盖当前页。
    queryFn: () =>
      request<Page<Content>>(`/api/v1/workspaces/${ws}/contents`, {
        params: { limit: pageSize, offset, ...(filter === 'all' ? {} : { status: filter }) },
      }),
  })

  const stale = useStaleMarks(ws)
  const staleByObject = indexByObject(stale.data)

  const items = contents.data?.items ?? []
  const total = contents.data?.total ?? 0

  return (
    <div className="mx-auto max-w-5xl px-8 py-10">
      <header className="mb-6">
        <h1 className="mt-1 font-display text-[28px] text-mist-100">内容创作</h1>
        <p className="mt-1 text-[13px] text-mist-300">这里按内容状态查看流水线。脚本形态在内容详情页的「脚本」里选，进入内容后才能切换。</p>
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
                <div className="flex items-center gap-2">
                  {staleByObject.has(c.id) ? <StaleBadge /> : null}
                  <StatusPill status={CONTENT_STATUS_TONE[c.status] ?? 'queued'} label={CONTENT_STATUS_LABELS[c.status] ?? c.status} />
                </div>
              </Card>
            </Link>
          ))}
        </div>
      )}
      {total > pageSize ? (
        <div className="mt-4 flex items-center justify-between text-[12px] text-fg-muted">
          <span>共 {total} 条内容</span>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - pageSize))}>
              上一页
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={!contents.data?.next_cursor}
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
