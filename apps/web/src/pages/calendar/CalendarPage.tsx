import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Card, EmptyState, ErrorState, Skeleton } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import { KIND_LABELS, KIND_TONE, type CalendarEntry } from '../../lib/publishing-types'
import { indexByObject, useStaleMarks } from '../../lib/staleness'
import { StaleBadge } from '../../components/StaleNotice'

function monthRange(d: Date): { start: string; end: string } {
  const start = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1))
  const end = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0, 23, 59, 59))
  return { start: start.toISOString(), end: end.toISOString() }
}

export function CalendarPage() {
  const ws = useWorkspaceId()
  const [cursor, setCursor] = useState(() => new Date())
  const { start, end } = monthRange(cursor)

  const entries = useQuery({
    queryKey: ['calendar', ws, start, end],
    queryFn: () =>
      request<Page<CalendarEntry>>(`/api/v1/workspaces/${ws}/calendar`, { params: { start, end } }),
  })

  const stale = useStaleMarks(ws)
  const staleByObject = indexByObject(stale.data)

  const byDay = new Map<string, CalendarEntry[]>()
  for (const e of entries.data?.items ?? []) {
    const key = e.at.slice(0, 10)
    byDay.set(key, [...(byDay.get(key) ?? []), e])
  }
  const days = [...byDay.keys()].sort()

  const shift = (n: number) => setCursor(new Date(Date.UTC(cursor.getUTCFullYear(), cursor.getUTCMonth() + n, 1)))

  return (
    <div className="mx-auto max-w-5xl px-8 py-10">
      <header className="mb-6 flex items-end justify-between">
        <div>
          <h1 className="mt-1 font-display text-[28px] text-mist-100">内容日历</h1>
          <p className="mt-1 text-[13px] text-mist-300">拍摄日、计划发布、实际发布是三个不同日期，分开显示。</p>
        </div>
        <div className="flex items-center gap-2 text-[13px]">
          <button onClick={() => shift(-1)} className="rounded border border-ink-700 px-2 py-1 text-fg-muted hover:text-mist-200">
            ←
          </button>
          <span className="text-mist-200">
            {cursor.getUTCFullYear()} 年 {cursor.getUTCMonth() + 1} 月
          </span>
          <button onClick={() => shift(1)} className="rounded border border-ink-700 px-2 py-1 text-fg-muted hover:text-mist-200">
            →
          </button>
        </div>
      </header>

      {entries.isLoading ? (
        <Skeleton className="h-40" />
      ) : entries.isError ? (
        <ErrorState error={entries.error} />
      ) : days.length === 0 ? (
        <EmptyState title="这个月没有排期" body="在内容详情里设置拍摄日或计划发布日，就会出现在这里。" />
      ) : (
        <div className="space-y-3">
          {days.map((day) => (
            <Card key={day} className="p-4">
              <p className="text-[12.5px] text-fg-muted">{day}</p>
              <div className="mt-2 space-y-1.5">
                {byDay.get(day)!.map((e, i) => (
                  <div key={`${e.content_id}-${e.kind}-${i}`} className="flex items-center gap-2 text-[13px]">
                    <span className={cx('w-16 text-[11.5px]', KIND_TONE[e.kind])}>{KIND_LABELS[e.kind]}</span>
                    <Link to={`/contents/${e.content_id}`} className="text-mist-100 hover:text-ember-400">
                      {e.title}
                    </Link>
                    <span className="text-fg-faint">{e.platform}</span>
                    {staleByObject.has(e.content_id) ? <StaleBadge /> : null}
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
