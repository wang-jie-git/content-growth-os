import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Button, Card, EmptyState, ErrorState, Skeleton } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import {
  EMBEDDING_STATUS_LABELS,
  MEMORY_STATUS_LABELS,
  MEMORY_TYPE_LABELS,
  type MemoryItem,
} from '../../lib/knowledge-types'

const input =
  'w-full rounded-md border border-ink-600 bg-ink-900 px-2 py-1.5 text-[12.5px] text-mist-100 outline-none focus:border-gold-400'
const defaultExpiry = () => {
  const date = new Date(Date.now() + 30 * 86_400_000)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function MemoryPanel() {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const [type, setType] = useState<'all' | MemoryItem['memory_type']>('all')
  const [form, setForm] = useState({
    memory_type: 'project' as MemoryItem['memory_type'],
    title: '',
    content: '',
    expires_at: defaultExpiry(),
  })
  const [open, setOpen] = useState(false)

  const list = useQuery({
    queryKey: ['memories', ws, type],
    queryFn: () =>
      request<Page<MemoryItem>>(`/api/v1/workspaces/${ws}/memories`, {
        params: { memory_type: type === 'all' ? undefined : type, limit: 100 },
      }),
  })
  const invalidate = () => void qc.invalidateQueries({ queryKey: ['memories', ws] })
  const create = useMutation({
    mutationFn: () =>
      request<MemoryItem>(`/api/v1/workspaces/${ws}/memories`, {
        method: 'POST',
        body: {
          memory_type: form.memory_type,
          scope_type: 'workspace',
          title: form.title,
          content: form.content,
          expires_at: form.memory_type === 'working' ? null : new Date(form.expires_at).toISOString(),
        },
      }),
    onSuccess: () => {
      setForm({ ...form, title: '', content: '' })
      setOpen(false)
      invalidate()
    },
  })
  const act = useMutation({
    mutationFn: (p: { id: string; action: 'approve' | 'reject' | 'archive'; expires_at?: string }) =>
      request<MemoryItem>(
        `/api/v1/workspaces/${ws}/memories/${p.id}/${p.action === 'archive' ? 'archive' : 'status'}`,
        {
          method: 'POST',
          body:
            p.action === 'archive'
              ? undefined
              : { approval_status: p.action === 'approve' ? 'approved' : 'rejected', expires_at: p.expires_at },
        },
      ),
    onSuccess: invalidate,
  })

  const items = list.data?.items ?? []
  return (
    <div className="mt-6">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div>
          <h2 className="text-[18px] text-mist-100">持久记忆与临时上下文</h2>
          <p className="mt-0.5 text-[12px] text-fg-muted">
            项目 / 品牌 / 生产 / 增长记忆须人工批准并设置复评日期；临时工作记忆默认 24 小时，不进入长期上下文。
          </p>
        </div>
        <Button className="ml-auto" size="sm" variant="outline" onClick={() => setOpen((v) => !v)}>
          {open ? '取消' : '新增记忆'}
        </Button>
      </div>
      {open ? (
        <Card className="mb-3 space-y-2 p-4">
          <div className="flex gap-2">
            <select
              className={input}
              value={form.memory_type}
              onChange={(e) => setForm({ ...form, memory_type: e.target.value as MemoryItem['memory_type'] })}
            >
              {Object.entries(MEMORY_TYPE_LABELS).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
            {form.memory_type !== 'working' ? (
              <input
                type="datetime-local"
                aria-label="记忆复评日期"
                className={input}
                value={form.expires_at}
                onChange={(e) => setForm({ ...form, expires_at: e.target.value })}
              />
            ) : null}
          </div>
          <input className={input} placeholder="记忆标题" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <textarea
            className={`${input} resize-y`}
            rows={3}
            placeholder="可复用的事实、约束或学习；注明适用条件"
            value={form.content}
            onChange={(e) => setForm({ ...form, content: e.target.value })}
          />
          <p className="text-[11.5px] text-fg-muted">当前控制台只开放工作区级作用域，避免误把记忆绑定到其他品牌或项目。</p>
          <Button size="sm" loading={create.isPending} disabled={!form.title || !form.content} onClick={() => create.mutate()}>
            保存为待批准
          </Button>
          {create.isError ? <p className="text-[12px] text-ember-400">{(create.error as Error).message}</p> : null}
        </Card>
      ) : null}
      <div className="mb-3 flex flex-wrap gap-1.5 text-[12px]">
        {(['all', 'working', 'project', 'brand', 'production', 'growth'] as const).map((key) => (
          <button
            key={key}
            className={`rounded-full border px-2.5 py-1 ${type === key ? 'border-ember-500/50 text-mist-100' : 'border-ink-700 text-fg-muted'}`}
            onClick={() => setType(key)}
          >
            {key === 'all' ? '全部' : MEMORY_TYPE_LABELS[key]}
          </button>
        ))}
      </div>
      {list.isLoading ? (
        <Skeleton className="h-24" />
      ) : list.isError ? (
        <ErrorState error={list.error} />
      ) : items.length === 0 ? (
        <EmptyState title="还没有记忆" body="手工新增，或等待后续 Agent 沉淀流程接入。" />
      ) : (
        <div className="space-y-2">
          {items.map((item) => (
            <Card key={item.id} className="p-3">
              <div className="flex items-start gap-3">
                <div className="min-w-0">
                  <p className="text-[13.5px] text-mist-100">{item.title}</p>
                  <p className="mt-1 text-[12px] text-mist-300">{item.content}</p>
                  <p className="mt-1 text-[11px] text-fg-muted">
                    {MEMORY_TYPE_LABELS[item.memory_type]} · {MEMORY_STATUS_LABELS[item.approval_status]} · 置信度 {item.confidence} · 复评{' '}
                    {item.expires_at ? new Date(item.expires_at).toLocaleString() : '无'} ·{' '}
                    {EMBEDDING_STATUS_LABELS[item.embedding_status ?? 'unavailable']}
                  </p>
                </div>
                <div className="ml-auto flex shrink-0 flex-wrap gap-1">
                  {item.memory_type !== 'working' && item.approval_status === 'proposed' ? (
                    <>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          act.mutate({
                            id: item.id,
                            action: 'approve',
                            expires_at: item.expires_at ?? new Date(Date.now() + 30 * 86_400_000).toISOString(),
                          })
                        }
                      >
                        批准
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => act.mutate({ id: item.id, action: 'reject' })}>
                        拒绝
                      </Button>
                    </>
                  ) : null}
                  {item.approval_status !== 'expired' ? (
                    <Button size="sm" variant="ghost" onClick={() => act.mutate({ id: item.id, action: 'archive' })}>
                      归档
                    </Button>
                  ) : null}
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
      {act.isError ? <p className="mt-2 text-[12px] text-ember-400">{(act.error as Error).message}</p> : null}
    </div>
  )
}
