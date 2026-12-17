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
import { shootAdvice, useWeatherForecast } from '../../lib/weather'
import { ProposalList } from './ProposalList'

function monthRange(d: Date): { start: string; end: string } {
  const start = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1))
  const end = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0, 23, 59, 59))
  return { start: start.toISOString(), end: end.toISOString() }
}

export function CalendarPage() {
  const ws = useWorkspaceId()
  const [cursor, setCursor] = useState(() => new Date())
  // Which project the proposal list writes into; proposals are project-scoped.
  const [projectFilter, setProjectFilter] = useState<string>('')
  const projects = useQuery({
    queryKey: ['projects-lite', ws],
    queryFn: () => request<Page<{ id: string; name: string }>>(`/api/v1/workspaces/${ws}/projects?limit=100`),
  })
  const { start, end } = monthRange(cursor)

  const entries = useQuery({
    queryKey: ['calendar', ws, start, end],
    queryFn: () =>
      request<Page<CalendarEntry>>(`/api/v1/workspaces/${ws}/calendar`, { params: { start, end } }),
  })

  const stale = useStaleMarks(ws)
  const staleByObject = indexByObject(stale.data)

  // Only ask for weather when a shoot day exists: a forecast nobody plans around is noise.
  const hasShootDay = (entries.data?.items ?? []).some((e) => e.kind === 'shoot')
  const forecast = useWeatherForecast(ws, 7, hasShootDay)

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

      {hasShootDay ? (
        <Card className="mb-4 p-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p className="text-[13px] font-medium text-mist-200">未来 7 天 · 外景参考</p>
            <p className="text-[11.5px] text-fg-muted">规则：降水概率 ≥50% 或大雨/雷暴 → 不宜；30–50% → 谨慎</p>
          </div>
          {forecast.isLoading ? (
            <p className="mt-2 text-[12px] text-fg-muted">读取中…</p>
          ) : forecast.data && !forecast.data.ok ? (
            <p className="mt-2 text-[12px] text-gold-400">
              天气不可用（{forecast.data.error_kind}）：{forecast.data.message}
            </p>
          ) : (
            <div className="mt-2 flex flex-wrap gap-2">
              {(forecast.data?.data?.days ?? []).map((day) => {
                const advice = shootAdvice(day)
                const tone =
                  advice.tone === 'good'
                    ? 'border-ink-700 text-mist-200'
                    : advice.tone === 'caution'
                      ? 'border-gold-400/40 text-gold-400'
                      : advice.tone === 'bad'
                        ? 'border-ember-400/40 text-ember-400'
                        : 'border-ink-700 text-fg-faint'
                return (
                  <div
                    key={day.date}
                    className={`rounded border px-2 py-1 text-[11.5px] ${tone}`}
                    title={advice.reason}
                  >
                    <span className="text-fg-muted">{day.date.slice(5)}</span>{' '}
                    <span>{day.temp_max_c === null ? '—' : `${Math.round(day.temp_max_c)}°`}</span>{' '}
                    <span>{advice.label}</span>
                  </div>
                )
              })}
            </div>
          )}
          {forecast.data?.source_url ? (
            <p className="mt-2 text-[11px] text-fg-faint">
              来源：{forecast.data.source_url.split('?')[0]}（读数即停，不补默认值）
            </p>
          ) : null}
        </Card>
      ) : null}

      <Card className="mb-4 p-4">
        <label className="text-[12.5px] text-mist-200">
          排期提案归属项目：
          <select
            className="ml-2 rounded border border-ink-700 bg-ink-950/60 px-2 py-1 text-[12.5px] text-mist-100"
            value={projectFilter}
            onChange={(e) => setProjectFilter(e.target.value)}
          >
            <option value="">（选择项目后显示提案）</option>
            {(projects.data?.items ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      </Card>

      <ProposalList ws={ws} projectId={projectFilter} />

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
