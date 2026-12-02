import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Button, Card, EmptyState, ErrorState, Skeleton, cx } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import { KnowledgeInspectionPanel } from './KnowledgeInspectionPanel'
import { MemoryPanel } from './MemoryPanel'
import {
  CATEGORY_LABELS,
  EMBEDDING_STATUS_LABELS,
  SCOPE_LABELS,
  SOURCE_LABELS,
  STATUS_LABELS,
  type KnowledgeItem,
} from '../../lib/knowledge-types'

const PAGE_SIZE = 20

const isExpired = (item: KnowledgeItem) => Boolean(item.expires_at && new Date(item.expires_at) < new Date())

type EditState = {
  title: string
  body: string
  category: string
  confidence: string
  expires_at: string
}

const toLocalInput = (iso: string | null) => {
  if (!iso) return ''
  const d = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

const toPayloadDate = (local: string) => (local ? new Date(local).toISOString() : null)

const editFrom = (item: KnowledgeItem): EditState => ({
  title: item.title,
  body: item.body,
  category: item.category,
  confidence: item.confidence,
  expires_at: toLocalInput(item.expires_at),
})

export function KnowledgePage() {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const [status, setStatus] = useState<'all' | 'proposed' | 'approved' | 'archived'>('all')
  const [activeOnly, setActiveOnly] = useState(false)
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const [form, setForm] = useState({ title: '', body: '', category: 'creative', scope_type: 'workspace' })
  const [open, setOpen] = useState(false)
  const [expanded, setExpanded] = useState<string | null>(null)
  const [edit, setEdit] = useState<{ id: string; wasApproved: boolean; values: EditState } | null>(null)

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setQuery(search.trim())
      setOffset(0)
    }, 300)
    return () => window.clearTimeout(timer)
  }, [search])

  const items = useQuery({
    queryKey: ['knowledge', ws, status, activeOnly, query, offset],
    queryFn: () =>
      request<Page<KnowledgeItem>>(`/api/v1/workspaces/${ws}/knowledge`, {
        params: {
          status_filter: status === 'all' ? undefined : status,
          active_only: activeOnly || undefined,
          query: query || undefined,
          limit: PAGE_SIZE,
          offset,
        },
      }),
  })

  const invalidate = () => void qc.invalidateQueries({ queryKey: ['knowledge', ws] })

  const create = useMutation({
    mutationFn: () =>
      request<KnowledgeItem>(`/api/v1/workspaces/${ws}/knowledge`, {
        method: 'POST',
        body: { ...form, confidence: 'low' },
      }),
    onSuccess: () => {
      setForm({ title: '', body: '', category: 'creative', scope_type: 'workspace' })
      setOpen(false)
      setOffset(0)
      invalidate()
    },
  })

  const setItemStatus = useMutation({
    mutationFn: (p: { id: string; status: string }) =>
      request<KnowledgeItem>(`/api/v1/workspaces/${ws}/knowledge/${p.id}/status`, {
        method: 'POST',
        body: { status: p.status },
      }),
    onSuccess: invalidate,
  })

  const update = useMutation({
    mutationFn: (p: { id: string; values: EditState }) =>
      request<KnowledgeItem>(`/api/v1/workspaces/${ws}/knowledge/${p.id}`, {
        method: 'PATCH',
        body: {
          title: p.values.title,
          body: p.values.body,
          category: p.values.category,
          confidence: p.values.confidence,
          expires_at: toPayloadDate(p.values.expires_at),
        },
      }),
    onSuccess: () => {
      setEdit(null)
      invalidate()
    },
  })

  const archive = useMutation({
    mutationFn: (id: string) =>
      request<KnowledgeItem>(`/api/v1/workspaces/${ws}/knowledge/${id}/archive`, { method: 'POST' }),
    onSuccess: invalidate,
  })

  const total = items.data?.total ?? 0

  return (
    <div className="mx-auto max-w-5xl px-8 py-10">
      <header className="mb-6 flex items-end justify-between">
        <div>
          <h1 className="mt-1 font-display text-[28px] text-mist-100">经验库</h1>
          <p className="mt-1 text-[13px] text-mist-300">
            只有<b>已批准</b>且未过期的经验会进入 AI 上下文。AI 提出的经验默认待批准；修改已批准内容会自动退回待批准。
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

      <div className="mb-4 flex flex-wrap items-center gap-2 text-[12.5px]">
        {(['all', 'proposed', 'approved', 'archived'] as const).map((f) => (
          <button
            key={f}
            onClick={() => {
              setStatus(f)
              setOffset(0)
            }}
            className={cx(
              'rounded-full border px-3 py-1',
              status === f ? 'border-ember-500/50 text-mist-100' : 'border-ink-700 text-fg-muted hover:text-mist-300',
            )}
          >
            {f === 'all' ? '全部' : STATUS_LABELS[f]}
          </button>
        ))}
        <label className="ml-2 flex cursor-pointer items-center gap-1.5 text-fg-muted">
          <input
            type="checkbox"
            checked={activeOnly}
            onChange={(e) => {
              setActiveOnly(e.target.checked)
              setOffset(0)
            }}
          />
          仅看当前生效
        </label>
        <input
          className="ml-auto w-56 rounded-md border border-ink-600 bg-ink-900 px-2 py-1 text-[12px] text-mist-100 outline-none focus:border-gold-400"
          type="search"
          aria-label="检索经验"
          placeholder="检索标题或正文…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <span className="text-fg-muted">共 {total} 条</span>
      </div>
      {query ? (
        <p className="mb-3 text-[11.5px] text-fg-muted">
          按关键词「{query}」匹配标题或正文，多个词需同时出现；这是字面检索，不是语义搜索。
        </p>
      ) : null}

      {items.isLoading ? (
        <Skeleton className="h-32" />
      ) : items.isError ? (
        <ErrorState error={items.error} />
      ) : items.data!.items.length === 0 ? (
        <EmptyState
          title={query ? '没有匹配的经验' : '还没有经验'}
          body={query ? '尝试更短的关键词，或清除检索查看全部。' : '可以在复盘中沉淀，或手工新增一条。AI 提出的会标为「待批准」。'}
        />
      ) : (
        <div className="space-y-2">
          {items.data!.items.map((item) => {
            const opened = expanded === item.id
            const editing = edit?.id === item.id
            return (
              <Card key={item.id} className="p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-[14px] text-mist-100">{item.title}</p>
                    <p className="mt-1 text-[12px] text-mist-300">{item.body}</p>
                  </div>
                  <div className="shrink-0 text-right text-[11.5px] text-fg-muted">
                    <p>{STATUS_LABELS[item.status]}</p>
                    <p>{SCOPE_LABELS[item.scope_type]}</p>
                  </div>
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-2 text-[11.5px] text-fg-muted">
                  <span className="rounded bg-ink-800 px-1.5 py-0.5">{CATEGORY_LABELS[item.category]}</span>
                  <span>{SOURCE_LABELS[item.source_type]}</span>
                  <span>· 置信度 {item.confidence}</span>
                  {isExpired(item) ? (
                    <span className="text-gold-400">已过期，不进入上下文</span>
                  ) : item.expires_at ? (
                    <span>有效期至 {new Date(item.expires_at).toLocaleString()}</span>
                  ) : (
                    <span>长期有效</span>
                  )}
                  <div className="ml-auto flex flex-wrap gap-1">
                    <button
                      onClick={() => {
                        setExpanded(opened ? null : item.id)
                        if (opened) setEdit(null)
                      }}
                      className="rounded border border-ink-600 px-2 py-0.5 hover:text-mist-100"
                    >
                      {opened ? '收起' : '详情'}
                    </button>
                    {item.status !== 'approved' && item.status !== 'archived' ? (
                      <button
                        onClick={() => setItemStatus.mutate({ id: item.id, status: 'approved' })}
                        className="rounded border border-ink-600 px-2 py-0.5 hover:text-moss-400"
                      >
                        批准
                      </button>
                    ) : null}
                    {item.status === 'proposed' ? (
                      <button
                        onClick={() => setItemStatus.mutate({ id: item.id, status: 'rejected' })}
                        className="rounded border border-ink-600 px-2 py-0.5 hover:text-ember-400"
                      >
                        拒绝
                      </button>
                    ) : null}
                  </div>
                </div>

                {opened ? (
                  <div className="mt-3 border-t border-ink-700 pt-3 text-[12px] text-mist-300">
                    <dl className="grid grid-cols-[120px_1fr] gap-y-1 text-[11.5px]">
                      <dt className="text-fg-muted">出处</dt>
                      <dd>
                        {SOURCE_LABELS[item.source_type]}
                        {item.source_ids.length > 0 ? ` · ${item.source_ids.join('、')}` : item.source_type === 'manual' ? ' · 人工录入' : ''}
                      </dd>
                      <dt className="text-fg-muted">作用域</dt>
                      <dd>{SCOPE_LABELS[item.scope_type]}</dd>
                      <dt className="text-fg-muted">创建时间</dt>
                      <dd>{new Date(item.created_at).toLocaleString()}</dd>
                      <dt className="text-fg-muted">批准时间</dt>
                      <dd>{item.approved_at ? new Date(item.approved_at).toLocaleString() : '未批准'}</dd>
                      <dt className="text-fg-muted">进入上下文</dt>
                      <dd>{item.status === 'approved' && !isExpired(item) ? '是（已批准且未过期）' : '否'}</dd>
                      <dt className="text-fg-muted">语义向量</dt>
                      <dd>{EMBEDDING_STATUS_LABELS[item.embedding_status ?? 'unavailable']}</dd>
                    </dl>
                    <KnowledgeInspectionPanel itemId={item.id} />

                    {editing ? (
                      <div className="mt-3 space-y-2">
                        {edit.wasApproved ? (
                          <p className="rounded border border-gold-400/30 bg-gold-400/10 px-2 py-1 text-[11.5px] text-gold-400">
                            保存后需重新批准，期间不会进入 AI 上下文。
                          </p>
                        ) : null}
                        <input
                          className={input}
                          value={edit.values.title}
                          onChange={(e) => setEdit({ ...edit, values: { ...edit.values, title: e.target.value } })}
                        />
                        <textarea
                          className={`${input} resize-y`}
                          rows={4}
                          value={edit.values.body}
                          onChange={(e) => setEdit({ ...edit, values: { ...edit.values, body: e.target.value } })}
                        />
                        <div className="grid grid-cols-2 gap-2">
                          <select
                            className={input}
                            value={edit.values.category}
                            onChange={(e) => setEdit({ ...edit, values: { ...edit.values, category: e.target.value } })}
                          >
                            {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
                              <option key={k} value={k}>
                                {v}
                              </option>
                            ))}
                          </select>
                          <input
                            className={input}
                            placeholder="置信度，如 low / medium / high"
                            value={edit.values.confidence}
                            onChange={(e) => setEdit({ ...edit, values: { ...edit.values, confidence: e.target.value } })}
                          />
                          <label className="col-span-2 flex items-center gap-2 text-[11.5px] text-fg-muted">
                            有效期（留空表示长期有效）
                            <input
                              type="datetime-local"
                              className={input}
                              value={edit.values.expires_at}
                              onChange={(e) => setEdit({ ...edit, values: { ...edit.values, expires_at: e.target.value } })}
                            />
                          </label>
                        </div>
                        <div className="flex gap-2">
                          <Button
                            size="sm"
                            loading={update.isPending}
                            disabled={!edit.values.title || !edit.values.body}
                            onClick={() => update.mutate({ id: item.id, values: edit.values })}
                          >
                            保存
                          </Button>
                          <Button size="sm" variant="ghost" onClick={() => setEdit(null)}>
                            取消
                          </Button>
                        </div>
                        {update.isError ? <p className="text-[12px] text-ember-400">{(update.error as Error).message}</p> : null}
                      </div>
                    ) : (
                      <div className="mt-3 flex flex-wrap gap-2">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => setEdit({ id: item.id, wasApproved: item.status === 'approved', values: editFrom(item) })}
                        >
                          编辑
                        </Button>
                        {item.status !== 'archived' ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            loading={archive.isPending && archive.variables === item.id}
                            onClick={() => {
                              if (window.confirm('归档后仍保留记录与出处，但不会再进入 AI 上下文。确定归档？')) {
                                archive.mutate(item.id)
                              }
                            }}
                          >
                            归档
                          </Button>
                        ) : (
                          <span className="self-center text-[11.5px] text-fg-muted">已归档，永久保留记录</span>
                        )}
                      </div>
                    )}
                    {archive.isError ? <p className="mt-2 text-[12px] text-ember-400">{(archive.error as Error).message}</p> : null}
                  </div>
                ) : null}
              </Card>
            )
          })}
        </div>
      )}

      {total > 0 ? (
        <div className="mt-4 flex items-center justify-between text-[12px] text-fg-muted">
          <span>
            {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} / {total}
          </span>
          <div className="flex gap-2">
            <Button size="sm" variant="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>
              上一页
            </Button>
            <Button
              size="sm"
              variant="ghost"
              disabled={offset + PAGE_SIZE >= total}
              onClick={() => setOffset(offset + PAGE_SIZE)}
            >
              下一页
            </Button>
          </div>
        </div>
      ) : null}
      <MemoryPanel />
    </div>
  )
}

const input =
  'w-full rounded border border-ink-600 bg-ink-950/60 px-2.5 py-1.5 text-[13px] text-mist-100 outline-none placeholder:text-fg-muted'
