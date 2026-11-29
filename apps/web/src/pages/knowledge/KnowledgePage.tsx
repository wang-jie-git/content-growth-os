import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Button, Card, EmptyState, ErrorState, Skeleton } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import {
  CATEGORY_LABELS,
  SCOPE_LABELS,
  SOURCE_LABELS,
  STATUS_LABELS,
  type KnowledgeItem,
} from '../../lib/knowledge-types'

const isExpired = (item: KnowledgeItem) => Boolean(item.expires_at && new Date(item.expires_at) < new Date())

export function KnowledgePage() {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const [status, setStatus] = useState<'all' | 'proposed' | 'approved'>('all')
  const [form, setForm] = useState({ title: '', body: '', category: 'creative', scope_type: 'workspace' })
  const [open, setOpen] = useState(false)

  const items = useQuery({
    queryKey: ['knowledge', ws, status],
    queryFn: () =>
      request<Page<KnowledgeItem>>(`/api/v1/workspaces/${ws}/knowledge`, {
        params: { status_filter: status === 'all' ? undefined : status },
      }),
  })

  const create = useMutation({
    mutationFn: () =>
      request<KnowledgeItem>(`/api/v1/workspaces/${ws}/knowledge`, {
        method: 'POST',
        body: { ...form, confidence: 'low' },
      }),
    onSuccess: () => {
      setForm({ title: '', body: '', category: 'creative', scope_type: 'workspace' })
      setOpen(false)
      void qc.invalidateQueries({ queryKey: ['knowledge', ws] })
    },
  })

  const setItemStatus = useMutation({
    mutationFn: (p: { id: string; status: string }) =>
      request<KnowledgeItem>(`/api/v1/workspaces/${ws}/knowledge/${p.id}/status`, {
        method: 'POST',
        body: { status: p.status },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['knowledge', ws] }),
  })

  return (
    <div className="mx-auto max-w-5xl px-8 py-10">
      <header className="mb-6 flex items-end justify-between">
        <div>
          <p className="text-[11px] uppercase tracking-[0.25em] text-ink-500">Knowledge</p>
          <h1 className="mt-1 font-display text-[28px] text-mist-100">经验库</h1>
          <p className="mt-1 text-[13px] text-mist-300">
            只有<b>已批准</b>且未过期的经验会进入 AI 上下文。AI 提出的经验默认待批准。
          </p>
        </div>
        <Button onClick={() => setOpen((v) => !v)}>{open ? '取消' : '新增经验'}</Button>
      </header>

      {open ? (
        <Card className="mb-4 p-4">
          <div className="space-y-2">
            <input
              className={input}
              placeholder="一条可复用的经验，一句话"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
            />
            <textarea
              className={`${input} resize-y`}
              rows={3}
              placeholder="什么情况下适用、为什么成立"
              value={form.body}
              onChange={(e) => setForm({ ...form, body: e.target.value })}
            />
            <div className="flex gap-2">
              <select className={input} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
              <select className={input} value={form.scope_type} onChange={(e) => setForm({ ...form, scope_type: e.target.value })}>
                <option value="workspace">全工作区（跨品牌共享）</option>
              </select>
              <Button size="sm" onClick={() => create.mutate()} loading={create.isPending} disabled={!form.title || !form.body}>
                保存
              </Button>
            </div>
            {create.isError ? <p className="text-[12px] text-ember-400">{(create.error as Error).message}</p> : null}
          </div>
        </Card>
      ) : null}

      <div className="mb-4 flex gap-2 text-[12.5px]">
        {(['all', 'proposed', 'approved'] as const).map((f) => (
          <button
            key={f}
            onClick={() => setStatus(f)}
            className={cx(
              'rounded-full border px-3 py-1',
              status === f ? 'border-ember-500/50 text-mist-100' : 'border-ink-700 text-ink-500 hover:text-mist-300',
            )}
          >
            {f === 'all' ? '全部' : STATUS_LABELS[f]}
          </button>
        ))}
      </div>

      {items.isLoading ? (
        <Skeleton className="h-32" />
      ) : items.isError ? (
        <ErrorState error={items.error} />
      ) : items.data!.items.length === 0 ? (
        <EmptyState title="还没有经验" body="可以在复盘中沉淀，或手工新增一条。AI 提出的会标为「待批准」。" />
      ) : (
        <div className="space-y-2">
          {items.data!.items.map((item) => (
            <Card key={item.id} className="p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-[14px] text-mist-100">{item.title}</p>
                  <p className="mt-1 text-[12px] text-mist-300">{item.body}</p>
                </div>
                <div className="shrink-0 text-right text-[11.5px] text-ink-500">
                  <p>{STATUS_LABELS[item.status]}</p>
                  <p>{SCOPE_LABELS[item.scope_type]}</p>
                </div>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-[11.5px] text-ink-500">
                <span className="rounded bg-ink-800 px-1.5 py-0.5">{CATEGORY_LABELS[item.category]}</span>
                <span>{SOURCE_LABELS[item.source_type]}</span>
                <span>· 置信度 {item.confidence}</span>
                {isExpired(item) ? <span className="text-gold-400">已过期，不进入上下文</span> : null}
                <div className="ml-auto flex gap-1">
                  {item.status !== 'approved' ? (
                    <button
                      onClick={() => setItemStatus.mutate({ id: item.id, status: 'approved' })}
                      className="rounded border border-ink-600 px-2 py-0.5 hover:text-moss-400"
                    >
                      批准
                    </button>
                  ) : null}
                  {item.status !== 'rejected' ? (
                    <button
                      onClick={() => setItemStatus.mutate({ id: item.id, status: 'rejected' })}
                      className="rounded border border-ink-600 px-2 py-0.5 hover:text-ember-400"
                    >
                      拒绝
                    </button>
                  ) : null}
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}

const input =
  'w-full rounded border border-ink-600 bg-ink-950/60 px-2.5 py-1.5 text-[13px] text-mist-100 outline-none placeholder:text-ink-500'
