import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { Button, Card, EmptyState, ErrorState, Skeleton } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import {
  INSIGHT_STATUS_LABELS,
  SUFFICIENCY_LABEL,
  type Analytics,
  type ImportPreview,
  type Insight,
} from '../../lib/analytics-types'

export function AnalyticsPage() {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const fileRef = useRef<HTMLInputElement>(null)
  const [projectId, setProjectId] = useState<string>('')
  const [preview, setPreview] = useState<ImportPreview | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [planId, setPlanId] = useState<string | null>(null)

  const projects = useQuery({
    queryKey: ['projects', ws],
    queryFn: () => request<Page<{ id: string; name: string }>>(`/api/v1/workspaces/${ws}/projects`),
  })

  const analytics = useQuery({
    queryKey: ['analytics', ws, projectId],
    queryFn: () => request<Analytics>(`/api/v1/workspaces/${ws}/analytics`, { params: { project_id: projectId || undefined } }),
  })

  const insights = useQuery({
    queryKey: ['insights', ws, projectId],
    queryFn: () =>
      request<Page<Insight>>(`/api/v1/workspaces/${ws}/insights`, { params: { project_id: projectId || undefined } }),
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
        body: { project_id: projectId || null, platform: 'douyin', source: 'platform_export', rows: preview!.rows },
      }),
    onSuccess: (r) => {
      setMessage(`已入库 ${r.written} 行`)
      setPreview(null)
      void qc.invalidateQueries({ queryKey: ['analytics', ws, projectId] })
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
      void qc.invalidateQueries({ queryKey: ['insights', ws, projectId] })
      void qc.invalidateQueries({ queryKey: ['analytics', ws, projectId] })
    },
  })

  const setStatus = useMutation({
    mutationFn: (p: { id: string; status: string }) =>
      request<Insight>(`/api/v1/workspaces/${ws}/insights/${p.id}/status`, { method: 'POST', body: { status: p.status } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['insights', ws, projectId] }),
  })

  const a = analytics.data
  const suff = a ? SUFFICIENCY_LABEL[a.sufficiency.level] : null

  return (
    <div className="mx-auto max-w-5xl px-8 py-10">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-[11px] uppercase tracking-[0.25em] text-ink-500">Analytics</p>
          <h1 className="mt-1 font-display text-[28px] text-mist-100">增长分析</h1>
          <p className="mt-1 text-[13px] text-mist-300">只分析真实导入的指标。数据不足时会明确说明，不会编趋势。</p>
        </div>
        <select
          className="rounded border border-ink-600 bg-ink-950/60 px-3 py-1.5 text-[13px] text-mist-100"
          value={projectId}
          onChange={(e) => setProjectId(e.target.value)}
        >
          <option value="">全部项目</option>
          {(projects.data?.items ?? []).map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </header>

      <Card className="mb-3 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-[13px] text-mist-100">导入平台数据</p>
            <p className="mt-1 text-[12px] text-ink-500">
              支持抖音创作者中心导出的 xlsx / csv。<b>解析后先给你核对，确认才入库。</b>
            </p>
          </div>
          <div className="flex gap-2">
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
            <p className="mt-1 text-ink-500">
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

      {a && a.series.length === 0 ? (
        <EmptyState title="还没有指标数据" body="先导入平台导出，或手工录入单条内容的数据。" />
      ) : null}

      {a && a.series.length > 0 && suff ? (
        <>
          <Card className={cx('mb-3 p-4', a.sufficiency.level === 'ok' ? 'border-moss-400/25' : 'border-gold-400/25')}>
            <div className="flex flex-wrap items-center gap-4">
              <span className={cx('text-[13px]', suff.tone)}>{suff.label}</span>
              <span className="text-[12.5px] text-ink-500">{suff.hint}</span>
            </div>
            <p className="mt-1 text-[12px] text-ink-500">{a.sufficiency.note}</p>
            <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-5">
              {[
                ['总播放', a.totals.views],
                ['点赞', a.totals.likes],
                ['评论', a.totals.comments],
                ['转发', a.totals.shares],
                ['净增粉', a.totals.followers_gained],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded border border-ink-700 p-2">
                  <p className="text-[11.5px] text-ink-500">{label}</p>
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
                    <span className="w-20 text-ink-500">{p.date}</span>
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

      {insights.data && insights.data.items.length > 0 ? (
        <div className="space-y-3">
          {insights.data.items.map((ins) => (
            <Card key={ins.id} className="p-4">
              <div className="flex items-start justify-between gap-3">
                <p className="text-[14px] text-mist-100">{ins.title}</p>
                <span className="shrink-0 text-[11.5px] text-ink-500">
                  置信度 {ins.confidence} · {INSIGHT_STATUS_LABELS[ins.status]}
                </span>
              </div>
              <div className="mt-2 grid gap-3 md:grid-cols-3 text-[12px]">
                <div>
                  <p className="text-ink-500">事实</p>
                  <ul className="text-mist-300">
                    {ins.facts.map((f, i) => (
                      <li key={i}>· {f.statement}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="text-ink-500">假设</p>
                  <ul className="text-mist-300">
                    {ins.hypotheses.map((h, i) => (
                      <li key={i}>· {h.statement}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="text-ink-500">建议</p>
                  <ul className="text-mist-300">
                    {ins.recommendations.length === 0 ? <li>· （数据不足，暂不建议行动）</li> : null}
                    {ins.recommendations.map((r, i) => (
                      <li key={i}>· {r.action}</li>
                    ))}
                  </ul>
                </div>
              </div>
              <div className="mt-3 flex gap-2">
                {['accepted', 'dismissed', 'applied'].map((s) => (
                  <button
                    key={s}
                    onClick={() => setStatus.mutate({ id: ins.id, status: s })}
                    className="rounded border border-ink-600 px-2 py-0.5 text-[11.5px] text-ink-500 hover:text-mist-200"
                  >
                    {INSIGHT_STATUS_LABELS[s]}
                  </button>
                ))}
              </div>
            </Card>
          ))}
        </div>
      ) : null}
    </div>
  )
}
