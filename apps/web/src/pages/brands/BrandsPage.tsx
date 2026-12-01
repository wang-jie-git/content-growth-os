import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, EmptyState, ErrorState, Field, Skeleton, inputClass } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useAuth, useWorkspaceId } from '../../lib/auth'
import type { BrandListItem } from '../../lib/brand-types'

export function BrandsPage() {
  const ws = useWorkspaceId()
  const { workspace } = useAuth()
  const qc = useQueryClient()
  const [showForm, setShowForm] = useState(false)
  const [name, setName] = useState('')
  const [industry, setIndustry] = useState('')
  const [description, setDescription] = useState('')
  const [offset, setOffset] = useState(0)
  const pageSize = 20

  const brands = useQuery({
    queryKey: ['brands', ws, offset],
    queryFn: () =>
      request<Page<BrandListItem>>(`/api/v1/workspaces/${ws}/brands`, { params: { limit: pageSize, offset } }),
  })

  const create = useMutation({
    mutationFn: () =>
      request<{ id: string }>(`/api/v1/workspaces/${ws}/brands`, {
        method: 'POST',
        body: { name, industry: industry || null, description: description || null },
      }),
    onSuccess: () => {
      setShowForm(false)
      setName('')
      setIndustry('')
      setDescription('')
      setOffset(0)
      void qc.invalidateQueries({ queryKey: ['brands', ws] })
    },
  })

  return (
    <div className="mx-auto max-w-6xl px-8 py-10">
      <header className="mb-8 flex items-end justify-between">
        <div>
          <h1 className="mt-1 font-display text-[28px] text-mist-100">品牌中心</h1>
          <p className="mt-1 text-[13px] text-mist-300">
            {workspace?.workspace.name} · Brand DNA 是所有 AI 创作的上游上下文，只有你批准的版本才会被引用。
          </p>
        </div>
        <Button onClick={() => setShowForm((v) => !v)}>{showForm ? '取消' : '新建品牌'}</Button>
      </header>

      {showForm ? (
        <Card className="mb-6 p-5">
          <div className="grid gap-4 md:grid-cols-2">
            <Field label="品牌名" hint="工作区内唯一">
              <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} placeholder="远山如" />
            </Field>
            <Field label="行业">
              <input className={inputClass} value={industry} onChange={(e) => setIndustry(e.target.value)} placeholder="服装零售" />
            </Field>
          </div>
          <div className="mt-4">
            <Field label="一句话描述" hint="这家店具体在做什么，谁在买">
              <input
                className={inputClass}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="杭州自营女装门店，主做通勤装与版型改造"
              />
            </Field>
          </div>
          <div className="mt-4 flex items-center gap-3">
            <Button onClick={() => create.mutate()} loading={create.isPending} disabled={!name.trim()}>
              创建
            </Button>
            {create.isError ? <span className="text-[12.5px] text-ember-400">{(create.error as Error).message}</span> : null}
          </div>
        </Card>
      ) : null}

      {brands.isLoading ? (
        <div className="space-y-2">
          <Skeleton className="h-20" />
          <Skeleton className="h-20" />
        </div>
      ) : brands.isError ? (
        <ErrorState error={brands.error} onRetry={() => void brands.refetch()} />
      ) : (brands.data?.items.length ?? 0) === 0 ? (
        <EmptyState
          title="还没有品牌"
          body="先建一个品牌，再完成一次简短访谈。AI 会据此起草 Brand DNA 草稿，但必须你点「批准」才会成为正式版本。"
          action={<Button onClick={() => setShowForm(true)}>新建品牌</Button>}
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {brands.data?.items.map((b) => {
            const pct = Math.round((b.completeness_score ?? 0) * 100)
            const state = b.current_version
              ? { label: `已批准 v${b.current_version}`, tone: 'text-moss-400 border-moss-400/30' }
              : b.latest_version
                ? { label: `草稿 v${b.latest_version} 待批准`, tone: 'text-gold-400 border-gold-400/30' }
                : { label: '尚未生成 DNA', tone: 'text-fg-muted border-ink-600' }
            return (
              <Link key={b.id} to={`/brands/${b.id}`} className="group">
                <Card className="h-full p-5 transition-colors group-hover:border-ink-500">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="font-display text-[19px] text-mist-100">{b.name}</p>
                      <p className="mt-0.5 text-[12px] text-fg-muted">{b.industry ?? '未填行业'}</p>
                    </div>
                    <span className={`rounded-full border px-2 py-0.5 text-[11px] ${state.tone}`}>{state.label}</span>
                  </div>
                  <p className="mt-3 line-clamp-2 text-[13px] leading-relaxed text-mist-300">{b.description ?? '暂无描述'}</p>
                  <div className="mt-4">
                    <div className="mb-1 flex items-center justify-between text-[11.5px] text-fg-muted">
                      <span>DNA 完整度</span>
                      <span>{pct}%</span>
                    </div>
                    <div className="h-1 overflow-hidden rounded-full bg-ink-700">
                      <div className="h-full rounded-full bg-ember-500" style={{ width: `${pct}%` }} />
                    </div>
                    {b.essential_missing.length > 0 ? (
                      <p className="mt-2 text-[11.5px] text-gold-400">缺核心段落：{b.essential_missing.join('、')}</p>
                    ) : null}
                  </div>
                </Card>
              </Link>
            )
          })}
        </div>
      )}
      {(brands.data?.total ?? 0) > pageSize ? (
        <div className="mt-4 flex items-center justify-between text-[12px] text-fg-muted">
          <span>共 {brands.data?.total} 个品牌</span>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - pageSize))}>
              上一页
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={!brands.data?.next_cursor}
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
