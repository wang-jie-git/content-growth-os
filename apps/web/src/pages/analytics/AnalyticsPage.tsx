import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { Button, Card, EmptyState, ErrorState, Skeleton } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useAuth, useWorkspaceId } from '../../lib/auth'
import {
  INSIGHT_STATUS_LABELS,
  SUFFICIENCY_LABEL,
  type AnalyticsOverview,
  type ImportPreview,
  type Insight,
  type InsightDraft,
  type InsightPatch,
  type ManualMetricInput,
  type PublishedContent,
} from '../../lib/analytics-types'

export function AnalyticsPage() {
  const ws = useWorkspaceId()
  const { workspace } = useAuth()
  const canEdit = workspace ? ['owner', 'admin', 'editor'].includes(workspace.role) : false
  const qc = useQueryClient()
  const fileRef = useRef<HTMLInputElement>(null)
  const [projectId, setProjectId] = useState<string>('')
  const [platform, setPlatform] = useState<string>('')
  const [dateFrom, setDateFrom] = useState<string>('')
  const [dateTo, setDateTo] = useState<string>('')
  const [importPlatform, setImportPlatform] = useState('douyin')
  const [preview, setPreview] = useState<ImportPreview | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [planId, setPlanId] = useState<string | null>(null)
  const [insightOffset, setInsightOffset] = useState(0)
  const insightPageSize = 20

  const projects = useQuery({
    queryKey: ['projects', ws],
    queryFn: () => request<Page<{ id: string; name: string }>>(`/api/v1/workspaces/${ws}/projects?limit=100`),
  })

  const filterParams = {
    project_id: projectId || undefined,
    platform: platform || undefined,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
  }

  const analytics = useQuery({
    queryKey: ['analytics', ws, projectId, platform, dateFrom, dateTo],
    queryFn: () => request<AnalyticsOverview>(`/api/v1/workspaces/${ws}/analytics/overview`, { params: filterParams }),
  })

  const insights = useQuery({
    queryKey: ['insights', ws, projectId, insightOffset],
    queryFn: () =>
      request<Page<Insight>>(`/api/v1/workspaces/${ws}/insights`, {
        params: { project_id: projectId || undefined, limit: insightPageSize, offset: insightOffset },
      }),
  })

  const upload = useMutation({
    mutationFn: async (file: File) => {
      const body = new FormData()
      body.append('file', file)
      const res = await fetch(`/api/v1/workspaces/${ws}/metrics/import-preview`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${JSON.parse(localStorage.getItem('cgos.tokens') ?? '{}').access_token ?? ''}`,
          'X-Workspace-Id': ws,
        },
        body,
      })
      if (!res.ok) throw new Error(`解析失败（${res.status}）`)
      return (await res.json()) as ImportPreview
    },
    onSuccess: (p) => {
      setPreview(p)
      setMessage(`解析出 ${p.row_count} 行，请核对后再入库`)
    },
    onError: (e) => setMessage(String((e as Error).message)),
  })

  const commit = useMutation({
    mutationFn: () =>
      request<{ written: number }>(`/api/v1/workspaces/${ws}/metrics/commit`, {
        method: 'POST',
        body: { project_id: projectId || null, platform: importPlatform, source: 'platform_export', rows: preview!.rows },
      }),
    onSuccess: (r) => {
      setMessage(`已入库 ${r.written} 行`)
      setPreview(null)
      void qc.invalidateQueries({ queryKey: ['analytics', ws] })
    },
  })

  const review = useMutation({
    mutationFn: () =>
      request<{ plan: { id: string } }>(`/api/v1/workspaces/${ws}/projects/${projectId}/growth-review`, { method: 'POST' }),
    onSuccess: (d) => setPlanId(d.plan.id),
  })

  const approve = useMutation({
    mutationFn: (id: string) => request<unknown>(`/api/v1/workspaces/${ws}/plans/${id}/approve`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['insights', ws] })
      void qc.invalidateQueries({ queryKey: ['analytics', ws] })
    },
  })

  const refreshAnalytics = () => void qc.invalidateQueries({ queryKey: ['analytics', ws] })

  const setStatus = useMutation({
    mutationFn: (p: { id: string; status: string }) =>
      request<Insight>(`/api/v1/workspaces/${ws}/insights/${p.id}/status`, { method: 'POST', body: { status: p.status } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['insights', ws] }),
  })

  const a = analytics.data
  const suff = a ? SUFFICIENCY_LABEL[a.sufficiency.level] : null

  return (
    <div className="mx-auto max-w-5xl px-8 py-10">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="mt-1 font-display text-[28px] text-mist-100">增长分析</h1>
          <p className="mt-1 text-[13px] text-mist-300">只分析真实导入的指标。数据不足时会明确说明，不会编趋势。</p>
        </div>
      </header>

      <Card className="mb-3 flex flex-wrap items-end gap-2 p-3">
        <label className="text-[12px] text-fg-muted">
          项目
          <select className={select} value={projectId} onChange={(e) => {
              setProjectId(e.target.value)
              setInsightOffset(0)
            }}>
            <option value="">全部项目</option>
            {(projects.data?.items ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-[12px] text-fg-muted">
          平台
          <select className={select} value={platform} onChange={(e) => setPlatform(e.target.value)}>
            <option value="">全部平台</option>
            <option value="douyin">抖音</option>
            <option value="shipinhao">视频号</option>
            <option value="xiaohongshu">小红书</option>
          </select>
        </label>
        <label className="text-[12px] text-fg-muted">
          从
          <input type="date" className={select} value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        </label>
        <label className="text-[12px] text-fg-muted">
          到
          <input type="date" className={select} value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        </label>
        {platform || dateFrom || dateTo || projectId ? (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setProjectId('')
              setPlatform('')
              setDateFrom('')
              setDateTo('')
            }}
          >
            清除筛选
          </Button>
        ) : null}
      </Card>

      <Card className="mb-3 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-[13px] text-mist-100">导入平台数据</p>
            <p className="mt-1 text-[12px] text-fg-muted">
              支持抖音创作者中心导出的 xlsx / csv。<b>解析后先给你核对，确认才入库。</b>
            </p>
          </div>
          <div className="flex gap-2">
            <select className={select} value={importPlatform} onChange={(e) => setImportPlatform(e.target.value)} aria-label="导入平台">
              <option value="douyin">抖音</option>
              <option value="shipinhao">视频号</option>
              <option value="xiaohongshu">小红书</option>
            </select>
            <input
              ref={fileRef}
              type="file"
              accept=".xlsx,.csv"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0]
                if (f) upload.mutate(f)
              }}
            />
            <Button variant="outline" size="sm" onClick={() => fileRef.current?.click()} loading={upload.isPending}>
              选择文件
            </Button>
            {preview ? (
              <Button size="sm" onClick={() => commit.mutate()} loading={commit.isPending}>
                确认入库 {preview.row_count} 行
              </Button>
            ) : null}
          </div>
        </div>
        {message ? <p className="mt-2 text-[12px] text-mist-300">{message}</p> : null}

        {preview ? (
          <div className="mt-3 rounded border border-gold-400/25 bg-gold-400/5 p-3 text-[12.5px]">
            <p className="text-gold-400">核对提示（尚未入库）</p>
            <p className="mt-1 text-fg-muted">
              类型 {preview.kind} · {preview.row_count} 行 · 充分性：{SUFFICIENCY_LABEL[preview.sufficiency.level].label}
            </p>
            {preview.anomalies.map((x, i) => (
              <p key={i} className="mt-1 text-gold-400">
                ⚠ {x}
              </p>
            ))}
            <div className="mt-2 max-h-40 overflow-auto font-mono text-[11.5px] text-mist-300">
              {preview.rows.map((r, i) => (
                <p key={i}>
                  {r.metric_date} · 播放 {String(r.values.views ?? '—')} · 完播 {String(r.values.completion_rate ?? '—')}
                </p>
              ))}
            </div>
          </div>
        ) : null}
      </Card>

      {analytics.isLoading ? <Skeleton className="h-40" /> : analytics.isError ? <ErrorState error={analytics.error} /> : null}

      {canEdit ? (
        <ManualMetricCard
          ws={ws}
          posts={a?.published_contents ?? []}
          defaultPlatform={importPlatform}
          onSaved={(msg) => {
            setMessage(msg)
            refreshAnalytics()
          }}
        />
      ) : null}

      {a && a.published_contents.length > 0 ? <PublishedList posts={a.published_contents} /> : null}

      {a && a.series.length > 0 && suff ? (
        <>
          <Card className={cx('mb-3 p-4', a.sufficiency.level === 'ok' ? 'border-moss-400/25' : 'border-gold-400/25')}>
            <div className="flex flex-wrap items-center gap-4">
              <span className={cx('text-[13px]', suff.tone)}>{suff.label}</span>
              <span className="text-[12.5px] text-fg-muted">{suff.hint}</span>
            </div>
            <p className="mt-1 text-[12px] text-fg-muted">{a.sufficiency.note}</p>
            <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-5">
              {[
                ['总播放', a.totals.views],
                ['点赞', a.totals.likes],
                ['评论', a.totals.comments],
                ['转发', a.totals.shares],
                ['净增粉', a.totals.followers_gained],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded border border-ink-700 p-2">
                  <p className="text-[11.5px] text-fg-muted">{label}</p>
                  <p className="font-mono text-[16px] text-mist-100">{value as number}</p>
                </div>
              ))}
            </div>
          </Card>

          <Card className="mb-3 p-4">
            <p className="text-[13px] text-mist-100">每日播放</p>
            <div className="mt-2 space-y-1">
              {a.series.slice(0, 14).map((p, i) => {
                const max = Math.max(...a.series.map((x) => x.views ?? 0), 1)
                const width = Math.round(((p.views ?? 0) / max) * 100)
                return (
                  <div key={i} className="flex items-center gap-2 text-[11.5px]">
                    <span className="w-20 text-fg-muted">{p.date}</span>
                    <div className="h-3 flex-1 rounded bg-ink-800">
                      <div className="h-3 rounded bg-ember-500/70" style={{ width: `${width}%` }} />
                    </div>
                    <span className="w-10 text-right font-mono text-mist-300">{p.views ?? 0}</span>
                  </div>
                )
              })}
            </div>
            {!a.sufficiency.may_conclude ? (
              <p className="mt-2 text-[11.5px] text-gold-400">⚠ 样本不足，上图仅用于确认数据是否导入正确，不构成趋势判断。</p>
            ) : null}
          </Card>

          {projectId ? (
            <Card className="mb-3 p-4">
              <div className="flex items-center justify-between">
                <p className="text-[13px] text-mist-100">增长复盘</p>
                <Button size="sm" onClick={() => review.mutate()} loading={review.isPending}>
                  发起复盘
                </Button>
              </div>
              {planId ? (
                <div className="mt-2 text-[12.5px]">
                  <p className="text-gold-400">复盘计划已创建，批准后调用模型。</p>
                  <Button size="sm" className="mt-2" onClick={() => approve.mutate(planId)} loading={approve.isPending}>
                    批准并生成
                  </Button>
                </div>
              ) : null}
              {review.isError ? <p className="mt-2 text-[12px] text-ember-400">{(review.error as Error).message}</p> : null}
            </Card>
          ) : null}
        </>
      ) : null}

      {a && a.series.length === 0 && a.published_contents.length === 0 ? (
        <EmptyState title="还没有指标数据" body="先导入平台导出，或在上方手工录入单条已发布内容的数据。" />
      ) : null}

      {insights.data && insights.data.items.length > 0 ? (
        <div className="space-y-3">
          {insights.data.items.map((ins) => (
            <Card key={ins.id} className="p-4">
              <div className="flex items-start justify-between gap-3">
                <p className="text-[14px] text-mist-100">{ins.title}</p>
                <span className="shrink-0 text-[11.5px] text-fg-muted">
                  置信度 {ins.confidence} · {INSIGHT_STATUS_LABELS[ins.status]}
                </span>
              </div>
              <div className="mt-2 grid gap-3 md:grid-cols-3 text-[12px]">
                <div>
                  <p className="text-fg-muted">事实</p>
                  <ul className="text-mist-300">
                    {ins.facts.map((f, i) => (
                      <li key={i}>· {f.statement}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="text-fg-muted">假设</p>
                  <ul className="text-mist-300">
                    {ins.hypotheses.map((h, i) => (
                      <li key={i}>· {h.statement}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="text-fg-muted">建议</p>
                  <ul className="text-mist-300">
                    {ins.recommendations.length === 0 ? <li>· （数据不足，暂不建议行动）</li> : null}
                    {ins.recommendations.map((r, i) => (
                      <li key={i}>· {r.action}</li>
                    ))}
                  </ul>
                </div>
              </div>
              <InsightEditor
                ws={ws}
                insight={ins}
                canEdit={canEdit}
                onSaved={() => void qc.invalidateQueries({ queryKey: ['insights', ws] })}
                statusButtons={['accepted', 'dismissed', 'applied'].map((status) => (
                  <button
                    key={status}
                    onClick={() => setStatus.mutate({ id: ins.id, status })}
                    className="rounded border border-ink-600 px-2 py-0.5 text-[11.5px] text-fg-muted hover:text-mist-200"
                  >
                    {INSIGHT_STATUS_LABELS[status]}
                  </button>
                ))}
              />
            </Card>
          ))}
        </div>
      ) : null}
      {insights.data && insights.data.total > insightPageSize ? (
        <div className="mt-4 flex items-center justify-between text-[12px] text-fg-muted">
          <span>共 {insights.data.total} 条洞察</span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={insightOffset === 0}
              onClick={() => setInsightOffset(Math.max(0, insightOffset - insightPageSize))}
            >
              上一页
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={!insights.data.next_cursor}
              onClick={() => setInsightOffset(insightOffset + insightPageSize)}
            >
              下一页
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  )
}


const select =
  'mt-1 block rounded border border-ink-600 bg-ink-950/60 px-2.5 py-1.5 text-[13px] text-mist-100 outline-none'
const input =
  'w-full rounded border border-ink-600 bg-ink-950/60 px-2.5 py-1.5 text-[13px] text-mist-100 outline-none placeholder:text-fg-muted'

function numberOrNull(value: string): number | null {
  if (value.trim() === '') return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

function todayLocal(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function ManualMetricCard({
  ws,
  posts,
  defaultPlatform,
  onSaved,
}: {
  ws: string
  posts: PublishedContent[]
  defaultPlatform: string
  onSaved: (message: string) => void
}) {
  const [postId, setPostId] = useState('')
  const [metricDate, setMetricDate] = useState(todayLocal())
  const [views, setViews] = useState('')
  const [likes, setLikes] = useState('')
  const [comments, setComments] = useState('')
  const [shares, setShares] = useState('')
  const [followers, setFollowers] = useState('')
  const [completion, setCompletion] = useState('')
  const [watchSeconds, setWatchSeconds] = useState('')
  const [notes, setNotes] = useState('')
  const [formError, setFormError] = useState<string | null>(null)

  const selected = posts.find((p) => p.publishing_record_id === postId) ?? null
  const recordPlatform = selected?.platform ?? defaultPlatform

  const save = useMutation({
    mutationFn: (body: ManualMetricInput) =>
      request<{ effect: string; metric: { id: string } }>(`/api/v1/workspaces/${ws}/metrics/manual`, {
        method: 'POST',
        body,
      }),
    onSuccess: (r) => {
      setFormError(null)
      onSaved(r.effect === 'updated' ? '已替换该内容当天的口径指标' : '已记录单条内容指标')
      setViews('')
      setLikes('')
      setComments('')
      setShares('')
      setFollowers('')
      setCompletion('')
      setWatchSeconds('')
      setNotes('')
    },
    onError: (e) => setFormError((e as Error).message),
  })

  const submit = () => {
    if (!selected) {
      setFormError('先选择一条已发布内容：账号级导出不能用在这里')
      return
    }
    const body: ManualMetricInput = {
      publishing_record_id: selected.publishing_record_id,
      platform: recordPlatform,
      metric_date: metricDate || todayLocal(),
      views: numberOrNull(views),
      likes: numberOrNull(likes),
      comments: numberOrNull(comments),
      shares: numberOrNull(shares),
      followers_gained: numberOrNull(followers),
      completion_rate: numberOrNull(completion),
      avg_watch_seconds: numberOrNull(watchSeconds),
      notes: notes.trim() || null,
    }
    if (![body.views, body.likes, body.comments, body.shares, body.followers_gained, body.completion_rate, body.avg_watch_seconds].some((v) => v !== null)) {
      setFormError('至少填写一项指标')
      return
    }
    setFormError(null)
    save.mutate(body)
  }

  if (posts.length === 0) {
    return (
      <Card className="mb-3 p-4">
        <p className="text-[13px] text-mist-100">手工录入单条内容指标</p>
        <p className="mt-1 text-[12px] text-fg-muted">
          暂无已发布内容。先在内容页登记发布结果，再回来录入该条内容的播放、互动等数据。
        </p>
      </Card>
    )
  }

  return (
    <Card className="mb-3 p-4">
      <p className="text-[13px] text-mist-100">手工录入单条内容指标</p>
      <p className="mt-1 text-[12px] text-fg-muted">
        按内容 + 日期 + 平台记录；同一天再次录入会替换该条手工数据。平台导出的账号级数据请走上方导入，不能混在单条内容上。
      </p>
      <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-[12px] text-fg-muted sm:col-span-2">
          已发布内容
          <select className={select + ' w-full'} value={postId} onChange={(e) => setPostId(e.target.value)}>
            <option value="">请选择</option>
            {posts.map((p) => (
              <option key={p.publishing_record_id} value={p.publishing_record_id}>
                {p.title} · {p.platform} · {new Date(p.published_at).toLocaleDateString('zh-CN')}
              </option>
            ))}
          </select>
        </label>
        <label className="text-[12px] text-fg-muted">
          日期
          <input type="date" className={input + ' mt-1'} value={metricDate} onChange={(e) => setMetricDate(e.target.value)} />
        </label>
        <div className="text-[12px] text-fg-muted">
          平台
          <p className="mt-2 text-[13px] text-mist-200">{selected ? recordPlatform : '选择内容后自动带出'}</p>
        </div>
        {([
          ['播放', views, setViews],
          ['点赞', likes, setLikes],
          ['评论', comments, setComments],
          ['转发', shares, setShares],
          ['净增粉', followers, setFollowers],
          ['完播率 %', completion, setCompletion],
          ['平均播放秒', watchSeconds, setWatchSeconds],
        ] as const).map(([label, value, setter]) => (
          <label key={String(label)} className="text-[12px] text-fg-muted">
            {label}
            <input
              type="number"
              min="0"
              className={input + ' mt-1'}
              value={value}
              onChange={(e) => (setter as (v: string) => void)(e.target.value)}
            />
          </label>
        ))}
        <label className="text-[12px] text-fg-muted sm:col-span-2 lg:col-span-4">
          备注（可选）
          <input className={input + ' mt-1'} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </label>
      </div>
      <div className="mt-3 flex items-center gap-3">
        <Button size="sm" onClick={submit} loading={save.isPending}>
          保存指标
        </Button>
        {formError ? <p className="text-[12px] text-ember-400">{formError}</p> : null}
        {save.isSuccess ? <p className="text-[12px] text-moss-400">已保存</p> : null}
      </div>
    </Card>
  )
}

function PublishedList({ posts }: { posts: PublishedContent[] }) {
  return (
    <Card className="mb-3 p-4">
      <p className="text-[13px] text-mist-100">已发布内容</p>
      <div className="mt-2 divide-y divide-ink-800">
        {posts.map((p) => (
          <div key={p.publishing_record_id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2 text-[12px]">
            <a className="min-w-40 flex-1 text-mist-200 hover:text-ember-400" href={`/contents/${p.content_id}`}>
              {p.title}
            </a>
            <span className="text-fg-muted">{p.platform}</span>
            <span className="text-fg-muted">{new Date(p.published_at).toLocaleDateString('zh-CN')}</span>
            <span className="w-32 text-right font-mono text-mist-300">
              {p.latest_metric ? `${p.latest_metric.views ?? 0} 播放` : '尚未录入'}
            </span>
          </div>
        ))}
      </div>
    </Card>
  )
}

function linesToItems(text: string): { statement: string }[] {
  return text
    .split('\n')
    .map((x) => x.trim())
    .filter(Boolean)
    .map((statement) => ({ statement }))
}

function itemsToLines(items: { statement?: string }[]): string {
  return items.map((x) => x.statement ?? '').filter(Boolean).join('\n')
}

function toDraft(ins: Insight): InsightDraft {
  return {
    title: ins.title,
    facts: itemsToLines(ins.facts),
    hypotheses: itemsToLines(ins.hypotheses),
    recommendations: ins.recommendations.map((r) => r.action).filter(Boolean).join('\n'),
    confidence: (['low', 'medium', 'high'].includes(ins.confidence) ? ins.confidence : 'low') as InsightDraft['confidence'],
  }
}

function InsightEditor({
  ws,
  insight,
  canEdit,
  onSaved,
  statusButtons,
}: {
  ws: string
  insight: Insight
  canEdit: boolean
  onSaved: () => void
  statusButtons: React.ReactNode
}) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState<InsightDraft>(() => toDraft(insight))
  const [error, setError] = useState<string | null>(null)

  const save = useMutation({
    mutationFn: (body: InsightPatch) =>
      request<Insight>(`/api/v1/workspaces/${ws}/insights/${insight.id}`, { method: 'PATCH', body }),
    onSuccess: () => {
      setEditing(false)
      setError(null)
      onSaved()
    },
    onError: (e) => setError((e as Error).message),
  })

  const submit = () => {
    if (!draft.title.trim()) {
      setError('标题不能为空')
      return
    }
    const body: InsightPatch = {
      title: draft.title.trim(),
      facts: linesToItems(draft.facts),
      hypotheses: linesToItems(draft.hypotheses),
      recommendations: linesToItems(draft.recommendations).map((r) => ({ action: r.statement, reason: '', evidence: [] })),
      confidence: draft.confidence,
    }
    save.mutate(body)
  }

  if (editing) {
    return (
      <div className="mt-3 space-y-2 rounded border border-ink-700 bg-ink-950/40 p-3">
        <label className="block text-[12px] text-fg-muted">
          标题
          <input className={input + ' mt-1'} value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
        </label>
        <div className="grid gap-2 md:grid-cols-3">
          {(
            [
              ['事实（每行一条）', 'facts'],
              ['假设（每行一条）', 'hypotheses'],
              ['建议（每行一条）', 'recommendations'],
            ] as const
          ).map(([label, key]) => (
            <label key={key} className="text-[12px] text-fg-muted">
              {label}
              <textarea
                className={input + ' mt-1 h-28 resize-y'}
                value={draft[key]}
                onChange={(e) => setDraft({ ...draft, [key]: e.target.value })}
              />
            </label>
          ))}
        </div>
        <label className="block text-[12px] text-fg-muted">
          置信度
          <select
            className={select}
            value={draft.confidence}
            onChange={(e) => setDraft({ ...draft, confidence: e.target.value as InsightDraft['confidence'] })}
          >
            <option value="low">低</option>
            <option value="medium">中</option>
            <option value="high">高</option>
          </select>
        </label>
        <div className="flex gap-2">
          <Button size="sm" onClick={submit} loading={save.isPending}>
            保存修订
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
            取消
          </Button>
        </div>
        {error ? <p className="text-[12px] text-ember-400">{error}</p> : null}
        <p className="text-[11.5px] text-fg-muted">编辑只修改措辞与证据记录，不改变状态，也不会回写 AI 原文以外的指标。</p>
      </div>
    )
  }

  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {statusButtons}
      {canEdit ? (
        <button
          onClick={() => {
            setDraft(toDraft(insight))
            setError(null)
            setEditing(true)
          }}
          className="rounded border border-ink-600 px-2 py-0.5 text-[11.5px] text-fg-muted hover:text-mist-200"
        >
          编辑
        </button>
      ) : null}
    </div>
  )
}
