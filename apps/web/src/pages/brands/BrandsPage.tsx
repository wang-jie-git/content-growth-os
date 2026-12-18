import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, EmptyState, ErrorState, Field, Skeleton, formatTime, inputClass } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useAuth, useWorkspaceId } from '../../lib/auth'
import type { BrandListItem } from '../../lib/brand-types'
import {
  FACT_FIELDS,
  factDraftFromBrand,
  factDraftFromWorkbench,
  factDraftToFacts,
  type FactDraft,
} from '../../lib/brand-facts'

type WorkbenchProduct = { id: string; name: string | null; category: string | null; brand: string | null; status: string | null }
type WorkbenchStrategy = {
  id: string | null
  brand_name: string | null
  market: string | null
  lang: string | null
  audience: unknown
  message: string | null
  channels: unknown
  status: string | null
  product_id: string | null
  product_name: string | null
  existing_cgos_ref: { local_type: string; local_id: string; synced_at: string | null } | null
}
type WorkbenchBrandCandidate = {
  key: string
  brand: string
  industry: string | null
  description: string | null
  website: string | null
  source_ids: string[]
  products: WorkbenchProduct[]
  strategies: WorkbenchStrategy[]
  existing_cgos_refs: { local_type: string; local_id: string; synced_at: string | null }[]
  requires_human_confirmation: boolean
  source: string
}
type WorkbenchBrandSourcePreview = {
  ok: boolean
  connector: string
  source: string
  source_url?: string | null
  source_portal_url?: string | null
  fetched_at?: string | null
  error_kind?: string | null
  message?: string
  read_only: boolean
  requires_human_confirmation: boolean
  candidates: WorkbenchBrandCandidate[]
  summary: { products: number; content_strategies: number; candidate_brands: number }
}

export function BrandsPage() {
  const ws = useWorkspaceId()
  const { workspace } = useAuth()
  const qc = useQueryClient()
  const [showForm, setShowForm] = useState(false)
  const [name, setName] = useState('')
  const [industry, setIndustry] = useState('')
  const [description, setDescription] = useState('')
  const [website, setWebsite] = useState('')
  const [factDraft, setFactDraft] = useState<FactDraft>(factDraftFromBrand({ facts: {} }))
  const [showFactDraft, setShowFactDraft] = useState(false)
  const [sourceNote, setSourceNote] = useState<string | null>(null)
  const [showWorkbench, setShowWorkbench] = useState(false)
  const [offset, setOffset] = useState(0)
  const pageSize = 20

  const brands = useQuery({
    queryKey: ['brands', ws, offset],
    queryFn: () =>
      request<Page<BrandListItem>>(`/api/v1/workspaces/${ws}/brands`, { params: { limit: pageSize, offset } }),
  })

  const workbenchSources = useMutation({
    mutationFn: () =>
      request<WorkbenchBrandSourcePreview>(`/api/v1/workspaces/${ws}/connectors/smart_trade_workbench/brand-sources`, {
        method: 'POST',
      }),
    onSuccess: (preview) => {
      setShowWorkbench(true)
      setSourceNote(
        preview.ok
          ? `只读预览 ${preview.summary.candidate_brands} 个候选品牌；不会自动创建或覆盖品牌基因`
          : `无法读取智能外贸工作台（${preview.error_kind ?? 'unavailable'}）：${preview.message ?? '未返回原因'}`,
      )
    },
    onError: (e: Error) => {
      setShowWorkbench(true)
      setSourceNote(`读取智能外贸工作台失败：${e.message}`)
    },
  })

  const create = useMutation({
    mutationFn: () =>
      request<{ id: string }>(`/api/v1/workspaces/${ws}/brands`, {
        method: 'POST',
        body: {
        name,
        industry: industry || null,
        description: description || null,
        website: website || null,
        facts: factDraftToFacts(factDraft, 'create'),
      },
      }),
    onSuccess: () => {
      setShowForm(false)
      setName('')
      setIndustry('')
      setDescription('')
      setWebsite('')
      setFactDraft(factDraftFromBrand({ facts: {} }))
      setShowFactDraft(false)
      setSourceNote(null)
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
            {workspace?.workspace.name} · 品牌基因是所有 AI 创作的上游上下文，只有你批准的版本才会被引用。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            onClick={() => workbenchSources.mutate()}
            loading={workbenchSources.isPending}
          >
            从智能外贸工作台读取
          </Button>
          <Button onClick={() => setShowForm((v) => !v)}>{showForm ? '取消' : '新建品牌'}</Button>
        </div>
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
            <Field label="独立站（可选）">
              <input
                className={inputClass}
                value={website}
                onChange={(e) => setWebsite(e.target.value)}
                placeholder="https://brand.example"
              />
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
          <div className="mt-4">
            <button
              className="text-[12.5px] text-fg-muted hover:text-mist-300"
              onClick={() => setShowFactDraft((v) => !v)}
            >
              {showFactDraft ? '收起品牌事实草稿' : '展开品牌事实草稿（需人工确认）'}
            </button>
            {showFactDraft ? (
              <div className="mt-3 grid gap-3 md:grid-cols-2">
                {FACT_FIELDS.map((field) => (
                  <Field key={field.key} label={field.label} hint={field.hint}>
                    {field.multiline ? (
                      <textarea
                        className={`${inputClass} font-mono text-[12.5px]`}
                        rows={3}
                        value={factDraft[field.key]}
                        onChange={(e) => setFactDraft((d) => ({ ...d, [field.key]: e.target.value }))}
                      />
                    ) : (
                      <input
                        className={inputClass}
                        value={factDraft[field.key]}
                        onChange={(e) => setFactDraft((d) => ({ ...d, [field.key]: e.target.value }))}
                      />
                    )}
                  </Field>
                ))}
              </div>
            ) : null}
          </div>
          <div className="mt-4 flex items-center gap-3">
            <Button onClick={() => create.mutate()} loading={create.isPending} disabled={!name.trim()}>
              创建并保存确认过的事实
            </Button>
            {create.isError ? <span className="text-[12.5px] text-ember-400">{(create.error as Error).message}</span> : null}
          </div>
        </Card>
      ) : null}

      {showWorkbench || workbenchSources.data ? (
        <Card className="mb-6 p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-[13px] font-medium text-mist-100">智能外贸工作台 · 品牌来源预览</p>
              <p className="mt-1 text-[12px] text-fg-muted">
                只读读取工作台的产品线与内容策略；资料缺失就留空，不会由 AI 补造，也不会自动写入 Brand DNA。
              </p>
            </div>
            {workbenchSources.data?.source_portal_url ? (
              <a
                className="text-[12px] text-gold-400 hover:underline"
                href={workbenchSources.data.source_portal_url}
                target="_blank"
                rel="noreferrer"
              >
                打开工作台 ↗
              </a>
            ) : null}
          </div>
          {sourceNote ? (
            <p className={`mt-3 text-[12px] ${workbenchSources.data?.ok ? 'text-fg-muted' : 'text-gold-400'}`}>{sourceNote}</p>
          ) : null}
          {workbenchSources.data?.ok && workbenchSources.data.fetched_at ? (
            <p className="mt-1 text-[11.5px] text-fg-faint">读取时间：{formatTime(workbenchSources.data.fetched_at)}</p>
          ) : null}
          {workbenchSources.data?.ok ? (
            (workbenchSources.data.candidates.length ?? 0) === 0 ? (
              <p className="mt-4 rounded-lg border border-dashed border-ink-700 p-4 text-[12.5px] text-fg-muted">
                工作台里还没有带品牌的产品线或内容策略。先在智能外贸工作台填写真实资料，再回来读取。
              </p>
            ) : (
              <div className="mt-4 grid gap-3 md:grid-cols-2">
                {workbenchSources.data.candidates.map((candidate) => (
                  <div key={candidate.key} className="rounded-lg border border-ink-700 bg-ink-950/30 p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className="text-[14px] font-medium text-mist-100">{candidate.brand}</p>
                        <p className="mt-0.5 text-[12px] text-fg-muted">
                          {candidate.industry ?? '类目未填'}
                          {candidate.description ? ` · ${candidate.description}` : ''}
                        </p>
                      </div>
                      <span className="shrink-0 rounded border border-ink-700 px-1.5 py-0.5 text-[11px] text-fg-muted">
                        需人工确认
                      </span>
                    </div>
                    <p className="mt-3 text-[11.5px] text-fg-faint">
                      产品 {candidate.products.length} 条 · 内容策略 {candidate.strategies.length} 条
                      {candidate.existing_cgos_refs.length > 0 ? ` · 已有 ${candidate.existing_cgos_refs.length} 条 CGOS 映射` : ''}
                    </p>
                    {candidate.strategies.some((strategy) => strategy.market || strategy.lang) ? (
                      <p className="mt-2 text-[11.5px] text-mist-300">
                        已填市场/语言：
                        {candidate.strategies
                          .filter((strategy) => strategy.market || strategy.lang)
                          .map((strategy) => [strategy.market, strategy.lang].filter(Boolean).join(' / '))
                          .join('；')}
                      </p>
                    ) : null}
                    <Button
                      className="mt-3"
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        setName(candidate.brand)
                        setIndustry(candidate.industry ?? '')
                        setDescription(candidate.description ?? '')
                        setWebsite(candidate.website ?? '')
                        setFactDraft(factDraftFromWorkbench(candidate))
                        setShowFactDraft(true)
                        setShowForm(true)
                        setSourceNote(
                          '已把工作台原始字段带入「品牌事实草稿」。真实卖点、认证与目标买家必须人工核实；创建后仍需人工生成并批准 Brand DNA。',
                        )
                      }}
                    >
                      带入新建品牌表单
                    </Button>
                  </div>
                ))}
              </div>
            )
          ) : null}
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
          body="先建一个品牌，再完成一次简短访谈。AI 会据此起草 品牌基因草稿，但必须你点「批准」才会成为正式版本。"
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
                : { label: '尚未生成品牌基因', tone: 'text-fg-muted border-ink-600' }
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
                      <span>品牌基因完整度</span>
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
