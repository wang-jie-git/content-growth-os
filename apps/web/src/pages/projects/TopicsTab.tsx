import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, EmptyState, ErrorState, Skeleton, formatTime } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import type { ProjectDetail } from '../../lib/project-types'
import { STATUS_LABELS, type Diversity, type Topic, type TopicBatch } from '../../lib/topic-types'
import { ScoreEditor } from './ScoreEditor'
import { TopicCard } from './TopicCard'

const FILTERS = ['all', 'idea', 'selected', 'converted', 'rejected'] as const

export function TopicsTab({ projectId, detail }: { projectId: string; detail: ProjectDetail }) {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('all')
  const [count, setCount] = useState(6)
  const [instruction, setInstruction] = useState('')
  const [editing, setEditing] = useState<Topic | null>(null)
  const [planId, setPlanId] = useState<string | null>(null)

  const topics = useQuery({
    queryKey: ['topics', ws, projectId],
    queryFn: () => request<Page<Topic>>(`/api/v1/workspaces/${ws}/topics?project_id=${projectId}`),
  })
  const batches = useQuery({
    queryKey: ['topic-batches', ws, projectId],
    queryFn: () => request<Page<TopicBatch>>(`/api/v1/workspaces/${ws}/projects/${projectId}/topic-batches`),
  })

  const latestBatch = batches.data?.items[0] ?? null
  const diversity = useQuery({
    queryKey: ['diversity', ws, latestBatch?.id],
    queryFn: () => request<Diversity>(`/api/v1/workspaces/${ws}/topic-batches/${latestBatch!.id}/diversity`),
    enabled: Boolean(latestBatch?.id),
  })

  const generate = useMutation({
    mutationFn: () =>
      request<{ plan: { id: string; status: string }; nodes: unknown[] }>(
        `/api/v1/workspaces/${ws}/projects/${projectId}/topics/generate-plan`,
        { method: 'POST', body: { count, instruction: instruction || null } },
      ),
    onSuccess: (d) => setPlanId(d.plan.id),
  })

  const approvePlan = useMutation({
    mutationFn: (id: string) => request<unknown>(`/api/v1/workspaces/${ws}/plans/${id}/approve`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['topics', ws, projectId] })
      void qc.invalidateQueries({ queryKey: ['topic-batches', ws, projectId] })
    },
  })

  const setStatus = useMutation({
    mutationFn: (payload: { id: string; status: string }) =>
      request<Topic>(`/api/v1/workspaces/${ws}/topics/${payload.id}/status`, { method: 'POST', body: { status: payload.status } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['topics', ws, projectId] }),
  })

  const convert = useMutation({
    mutationFn: (id: string) =>
      request<{ id: string }>(`/api/v1/workspaces/${ws}/topics/${id}/content`, { method: 'POST', body: {} }),
    onSuccess: (c) => {
      void qc.invalidateQueries({ queryKey: ['topics', ws, projectId] })
      window.location.href = `/contents/${c.id}`
    },
  })

  const items = useMemo(() => {
    const all = topics.data?.items ?? []
    return filter === 'all' ? all : all.filter((t) => t.status === filter)
  }, [topics.data, filter])

  const hasStrategy = Boolean(detail.current_strategy)

  return (
    <div className="space-y-4">
      <Card className="p-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-[13px] text-mist-200">生成选题池</p>
            <p className="mt-1 text-[12px] text-fg-muted">
              在已批准策略下批量生成。计划需要你批准后才执行，生成结果全部可编辑、可淘汰。
            </p>
          </div>
          <div className="flex items-end gap-2">
            <label className="text-[12px] text-fg-muted">
              条数
              <select
                className="ml-1 rounded border border-ink-600 bg-ink-950/60 px-2 py-1 text-[12.5px] text-mist-100"
                value={count}
                onChange={(e) => setCount(Number(e.target.value))}
              >
                {[4, 6, 8, 10, 12].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
            <Button onClick={() => generate.mutate()} loading={generate.isPending} disabled={!hasStrategy}>
              生成选题计划
            </Button>
          </div>
        </div>
        <input
          className="mt-3 w-full rounded border border-ink-600 bg-ink-950/60 px-3 py-2 text-[13px] text-mist-100 outline-none placeholder:text-fg-muted"
          placeholder="补充要求（可选）：例如「偏版型细节，不要泛泛的穿搭建议」"
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
        />
        {!hasStrategy ? (
          <p className="mt-2 text-[12px] text-gold-400">需要先在「策略」页批准一份策略，选题必须挂在策略下。</p>
        ) : null}
        {generate.isError ? <p className="mt-2 text-[12px] text-ember-400">{(generate.error as Error).message}</p> : null}

        {planId ? (
          <div className="mt-3 rounded-lg border border-gold-400/25 bg-gold-400/5 p-3 text-[12.5px]">
            <p className="text-gold-400">计划已创建，等待你批准后才会调用模型。</p>
            <div className="mt-2 flex gap-2">
              <Button size="sm" loading={approvePlan.isPending} onClick={() => approvePlan.mutate(planId)}>
                批准并执行
              </Button>
              <Link to={`/projects/${projectId}`} className="text-[12px] text-fg-muted hover:text-mist-300">
                在计划页查看 →
              </Link>
            </div>
            {approvePlan.isError ? <p className="mt-2 text-[12px] text-ember-400">{(approvePlan.error as Error).message}</p> : null}
          </div>
        ) : null}
      </Card>

      {diversity.data ? <DiversityBanner data={diversity.data} batch={latestBatch} /> : null}

      <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
        {FILTERS.map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={cx(
              'rounded-full border px-3 py-1',
              filter === f ? 'border-ember-500/50 text-mist-100' : 'border-ink-700 text-fg-muted hover:text-mist-300',
            )}
          >
            {f === 'all' ? '全部' : STATUS_LABELS[f]}
            {f !== 'all' ? ` ${(topics.data?.items ?? []).filter((t) => t.status === f).length}` : ` ${topics.data?.total ?? 0}`}
          </button>
        ))}
      </div>

      {topics.isLoading ? (
        <Skeleton className="h-40" />
      ) : topics.isError ? (
        <ErrorState error={topics.error} />
      ) : items.length === 0 ? (
        // The same copy was shown for every filter, so an empty "selected" tab claimed
        // there were no topics at all while 30 were sitting in the "all" tab.
        filter === 'all' ? (
          <EmptyState
            title="还没有选题"
            body={hasStrategy ? '点上方「生成选题计划」，AI 会在策略与支柱下提出一批带评分的选题。' : '先批准策略。'}
          />
        ) : (
          <EmptyState
            title={`还没有${STATUS_LABELS[filter]}的选题`}
            body={`「全部」里有 ${topics.data?.total ?? 0} 条，切换过去选中它们。`}
          />
        )
      ) : (
        <div className="grid gap-3">
          {items.map((t) => (
            <TopicCard
              key={t.id}
              topic={t}
              onEdit={() => setEditing(t)}
              onStatus={(status) => setStatus.mutate({ id: t.id, status })}
              onConvert={() => convert.mutate(t.id)}
              busy={setStatus.isPending || convert.isPending}
            />
          ))}
        </div>
      )}

      {editing ? (
        <ScoreEditor
          ws={ws}
          topic={editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            void qc.invalidateQueries({ queryKey: ['topics', ws, projectId] })
          }}
        />
      ) : null}
    </div>
  )
}

function DiversityBanner({ data, batch }: { data: Diversity; batch: TopicBatch | null }) {
  const tone = data.ok ? 'border-moss-400/25 bg-moss-400/5 text-moss-400' : 'border-gold-400/25 bg-gold-400/5 text-gold-400'
  return (
    <Card className={cx('p-3 text-[12.5px]', tone)}>
      <div className="flex flex-wrap items-center gap-3">
        <span>{data.ok ? '这批选题覆盖均衡' : '这批选题有同质化问题'}</span>
        <span className="text-fg-muted">
          支柱 {data.pillars} · 格式 {data.formats} · 重复 {data.duplicate_pairs}
          {data.dominant_ratio ? ` · 主钩子形态 ${Math.round(data.dominant_ratio * 100)}%` : ''}
        </span>
        {batch ? <span className="text-fg-muted">共 {batch.created_count} 条，丢弃重复 {batch.duplicates_dropped}</span> : null}
        {batch ? <span className="text-fg-faint">{formatTime(batch.created_at)}</span> : null}
      </div>
      {data.warnings.length > 0 ? (
        <ul className="mt-1 space-y-0.5">
          {data.warnings.map((w, i) => (
            <li key={i}>⚠ {w}</li>
          ))}
        </ul>
      ) : null}
    </Card>
  )
}

