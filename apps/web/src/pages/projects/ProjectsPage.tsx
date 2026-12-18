import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, EmptyState, ErrorState, Field, Skeleton, inputClass } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import type { BrandListItem } from '../../lib/brand-types'
import { DOMESTIC_PLATFORMS, FOREIGN_PLATFORMS } from '../../lib/labels'
import {
  BUYER_TYPE_LABELS,
  MARKET_LABELS,
  OBJECTIVE_LABELS,
  PLATFORM_LABELS,
  PROJECT_STATUS_LABELS,
  type Project,
} from '../../lib/project-types'

const STATUS_TONE: Record<string, string> = {
  planning: 'text-gold-400 border-gold-400/30',
  active: 'text-moss-400 border-moss-400/30',
  paused: 'text-mist-300 border-ink-500',
  completed: 'text-mist-300 border-ink-500',
  archived: 'text-fg-muted border-ink-600',
}

export function ProjectsPage() {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const [showForm, setShowForm] = useState(false)
  const [brandId, setBrandId] = useState('')
  const [name, setName] = useState('')
  const [objective, setObjective] = useState('leads')
  const [platform, setPlatform] = useState('shipinhao')
  const [market, setMarket] = useState('domestic')
  const [locale, setLocale] = useState('zh-CN')
  const [buyerType, setBuyerType] = useState('end_consumer')
  const [metric, setMetric] = useState('')
  const [offset, setOffset] = useState(0)
  const pageSize = 20

  const projects = useQuery({
    queryKey: ['projects', ws, offset],
    queryFn: () => request<Page<Project>>(`/api/v1/workspaces/${ws}/projects`, { params: { limit: pageSize, offset } }),
  })
  // The create form needs more than one page of brand options; list pagination is separate.
  const brands = useQuery({
    queryKey: ['brands', ws, 'options'],
    queryFn: () => request<Page<BrandListItem>>(`/api/v1/workspaces/${ws}/brands?limit=100`),
  })

  const create = useMutation({
    mutationFn: () =>
      request<Project>(`/api/v1/workspaces/${ws}/projects`, {
        method: 'POST',
        body: {
          brand_id: brandId,
          name,
          objective,
          primary_platform: platform,
          market,
          locale: locale || null,
          buyer_type: buyerType || null,
          success_metrics: metric ? [metric] : [],
        },
      }),
    onSuccess: () => {
      setShowForm(false)
      setName('')
      setMetric('')
      setOffset(0)
      void qc.invalidateQueries({ queryKey: ['projects', ws] })
    },
  })

  const brandList = brands.data?.items ?? []
  const brandById = new Map(brandList.map((b) => [b.id, b]))

  return (
    <div className="mx-auto max-w-6xl px-8 py-10">
      <header className="mb-8 flex items-end justify-between">
        <div>
          <h1 className="mt-1 font-display text-[28px] text-mist-100">内容项目</h1>
          <p className="mt-1 text-[13px] text-mist-300">一个项目 = 一个品牌目标 + 一段时间 + 一套策略。</p>
        </div>
        <Button onClick={() => setShowForm((v) => !v)} disabled={brandList.length === 0}>
          {showForm ? '取消' : '新建项目'}
        </Button>
      </header>

      {brandList.length === 0 && !brands.isLoading ? (
        <EmptyState
          title="还没有品牌"
          body="项目必须挂在一个品牌下。先去品牌中心建立品牌并批准一份 品牌基因。"
          action={<Link to="/brands"><Button>去品牌中心</Button></Link>}
        />
      ) : null}

      {showForm ? (
        <Card className="mb-6 p-5">
          <div className="grid gap-4 md:grid-cols-2">
            <Field label="品牌">
              <select className={inputClass} value={brandId} onChange={(e) => setBrandId(e.target.value)}>
                <option value="">选择品牌</option>
                {brandList.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                    {b.current_version ? `（正式品牌基因 v${b.current_version}）` : '（尚无正式品牌基因）'}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="项目名">
              <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} placeholder="通勤版型号 · 视频号" />
            </Field>
            <Field label="首要目标">
              <select className={inputClass} value={objective} onChange={(e) => setObjective(e.target.value)}>
                {Object.entries(OBJECTIVE_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="主平台">
              <select className={inputClass} value={platform} onChange={(e) => setPlatform(e.target.value)}>
                <optgroup label="国内平台">
                  {DOMESTIC_PLATFORMS.map((k) => (
                    <option key={k} value={k}>
                      {PLATFORM_LABELS[k] ?? k}
                    </option>
                  ))}
                </optgroup>
                <optgroup label="外贸平台">
                  {FOREIGN_PLATFORMS.map((k) => (
                    <option key={k} value={k}>
                      {PLATFORM_LABELS[k] ?? k}
                    </option>
                  ))}
                </optgroup>
              </select>
            </Field>
            <Field label="市场">
              <select className={inputClass} value={market} onChange={(e) => setMarket(e.target.value)}>
                {Object.entries(MARKET_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="内容语言 / locale" hint="例如 zh-CN、en-US、ar-SA、es-ES、pt-BR">
              <input className={inputClass} value={locale} onChange={(e) => setLocale(e.target.value)} placeholder="zh-CN" />
            </Field>
            <Field label="目标买家类型">
              <select className={inputClass} value={buyerType} onChange={(e) => setBuyerType(e.target.value)}>
                {Object.entries(BUYER_TYPE_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <div className="mt-4">
            <Field label="成功指标" hint="要能观测；没有基线就写「需建立基线：…」">
              <input className={inputClass} value={metric} onChange={(e) => setMetric(e.target.value)} placeholder="需建立基线：每周到店咨询数" />
            </Field>
          </div>
          <div className="mt-4 flex items-center gap-3">
            <Button onClick={() => create.mutate()} loading={create.isPending} disabled={!brandId || !name.trim()}>
              创建项目
            </Button>
            {create.isError ? <span className="text-[12.5px] text-ember-400">{(create.error as Error).message}</span> : null}
          </div>
        </Card>
      ) : null}

      {projects.isLoading ? (
        <Skeleton className="h-24" />
      ) : projects.isError ? (
        <ErrorState error={projects.error} />
      ) : (projects.data?.items.length ?? 0) === 0 ? (
        brandList.length > 0 ? (
          <EmptyState title="还没有项目" body="选一个品牌，建立一个有明确目标与指标的内容项目。" action={<Button onClick={() => setShowForm(true)}>新建项目</Button>} />
        ) : null
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {projects.data?.items.map((p) => (
            <Link key={p.id} to={`/projects/${p.id}`} className="group">
              <Card className="h-full p-5 transition-colors group-hover:border-ink-500">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="font-display text-[19px] text-mist-100">{p.name}</p>
                    <p className="mt-0.5 text-[12px] text-fg-muted">
                      {brandById.get(p.brand_id)?.name ?? '未知品牌'} · {PLATFORM_LABELS[p.primary_platform] ?? p.primary_platform} ·{' '}
                      {MARKET_LABELS[p.market ?? ''] ?? p.market ?? '未设市场'} ·{' '}
                      {BUYER_TYPE_LABELS[p.buyer_type ?? ''] ?? p.buyer_type ?? '未设买家类型'} ·{' '}
                      {OBJECTIVE_LABELS[p.objective] ?? p.objective}
                    </p>
                  </div>
                  <span className={`rounded-full border px-2 py-0.5 text-[11px] ${STATUS_TONE[p.status] ?? ''}`}>
                    {PROJECT_STATUS_LABELS[p.status] ?? p.status}
                  </span>
                </div>
                {p.success_metrics.length > 0 ? (
                  <p className="mt-3 text-[12.5px] text-mist-300">
                    指标：{p.success_metrics.slice(0, 2).join('；')}
                  </p>
                ) : (
                  <p className="mt-3 text-[12.5px] text-gold-400">未设定成功指标 —— 会阻碍策略批准</p>
                )}
              </Card>
            </Link>
          ))}
        </div>
      )}
      {(projects.data?.total ?? 0) > pageSize ? (
        <div className="mt-4 flex items-center justify-between text-[12px] text-fg-muted">
          <span>共 {projects.data?.total} 个项目</span>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - pageSize))}>
              上一页
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={!projects.data?.next_cursor}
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
