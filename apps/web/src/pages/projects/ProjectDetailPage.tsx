import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Button, Card, ErrorState, Skeleton, StatusPill } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import {
  BUYER_TYPE_LABELS,
  MARKET_LABELS,
  OBJECTIVE_LABELS,
  PLATFORM_LABELS,
  PROJECT_STATUS_LABELS,
  type Pillar,
  type PlanDetail,
  type ProjectDetail,
  type Strategy,
} from '../../lib/project-types'
import { OverviewTab } from './OverviewTab'
import { PlanGraph } from './PlanGraph'
import { StrategyTab } from './StrategyTab'
import { TopicsTab } from './TopicsTab'
import { PlanPicker } from './PlanPicker'

const TABS = [
  { key: 'overview', label: '概览' },
  { key: 'strategy', label: '策略' },
  { key: 'topics', label: '选题池' },
  { key: 'pillars', label: '内容支柱' },
  { key: 'plans', label: '执行计划' },
] as const

export function useProject(ws: string, id: string | undefined) {
  return useQuery({
    queryKey: ['project', ws, id],
    queryFn: () => request<ProjectDetail>(`/api/v1/workspaces/${ws}/projects/${id}`),
    enabled: Boolean(id),
  })
}

export function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>()
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const [tab, setTab] = useState<(typeof TABS)[number]['key']>('overview')
  const [planId, setPlanId] = useState<string | null>(null)
  const [instruction, setInstruction] = useState('')

  const detail = useProject(ws, projectId)
  const strategies = useQuery({
    queryKey: ['strategies', ws, projectId],
    queryFn: () => request<Page<Strategy>>(`/api/v1/workspaces/${ws}/projects/${projectId}/strategies?limit=100`),
    enabled: Boolean(projectId),
  })
  const pillars = useQuery({
    queryKey: ['pillars', ws, projectId],
    queryFn: () => request<Page<Pillar>>(`/api/v1/workspaces/${ws}/projects/${projectId}/pillars?limit=100`),
    enabled: Boolean(projectId),
  })
  const plans = useQuery({
    queryKey: ['plans', ws, projectId],
    queryFn: () => request<Page<{ id: string; status: string; created_at: string }>>(
      `/api/v1/workspaces/${ws}/projects/${projectId}/plans`,
    ),
    enabled: Boolean(projectId),
  })
  const plan = useQuery({
    queryKey: ['plan', ws, planId],
    queryFn: () => request<PlanDetail>(`/api/v1/workspaces/${ws}/plans/${planId}`),
    enabled: Boolean(planId),
    refetchInterval: (q) => (q.state.data && ['running', 'awaiting_approval'].includes(q.state.data.plan.status) ? 3000 : false),
  })

  useEffect(() => {
    if (!planId && plans.data?.items.length) setPlanId(plans.data.items[0].id)
  }, [plans.data, planId])

  const refreshAll = () => {
    void qc.invalidateQueries({ queryKey: ['project', ws, projectId] })
    void qc.invalidateQueries({ queryKey: ['strategies', ws, projectId] })
    void qc.invalidateQueries({ queryKey: ['pillars', ws, projectId] })
    void qc.invalidateQueries({ queryKey: ['plans', ws, projectId] })
  }

  const startPlan = useMutation({
    mutationFn: () =>
      request<PlanDetail>(`/api/v1/workspaces/${ws}/projects/${projectId}/strategy/plan`, {
        method: 'POST',
        body: { instruction: instruction || null },
      }),
    onSuccess: (d) => {
      setPlanId(d.plan.id)
      setTab('plans')
      refreshAll()
    },
  })

  const approvePlan = useMutation({
    mutationFn: (id: string) => request<PlanDetail>(`/api/v1/workspaces/${ws}/plans/${id}/approve`, { method: 'POST' }),
    onSuccess: (d) => {
      setPlanId(d.plan.id)
      void qc.invalidateQueries({ queryKey: ['plan', ws, d.plan.id] })
      refreshAll()
    },
  })

  const resumePlan = useMutation({
    mutationFn: (id: string) => request<PlanDetail>(`/api/v1/workspaces/${ws}/plans/${id}/resume`, { method: 'POST' }),
    onSuccess: (d) => {
      void qc.invalidateQueries({ queryKey: ['plan', ws, d.plan.id] })
      refreshAll()
    },
  })

  const revisePlan = useMutation({
    mutationFn: ({ id, note }: { id: string; note: string | null }) =>
      request<PlanDetail>(`/api/v1/workspaces/${ws}/plans/${id}/revisions`, { method: 'POST', body: { note } }),
    onSuccess: (d) => {
      void qc.invalidateQueries({ queryKey: ['plan', ws, d.plan.id] })
      refreshAll()
    },
  })

  if (detail.isLoading) return <div className="mx-auto max-w-6xl px-8 py-10"><Skeleton className="h-72" /></div>
  if (detail.isError) return <div className="mx-auto max-w-6xl px-8 py-10"><ErrorState error={detail.error} onRetry={() => void detail.refetch()} /></div>

  const d = detail.data!
  const p = d.project
  const current = d.current_strategy
  const latestDraft = strategies.data?.items.find((s) => s.status === 'draft') ?? null

  return (
    <div className="mx-auto max-w-6xl px-8 py-10">
      <Link to="/projects" className="text-[12.5px] text-fg-muted hover:text-mist-300">
        ← 内容项目
      </Link>
      <header className="mt-3 mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-[28px] text-mist-100">{p.name}</h1>
          <p className="mt-1 text-[13px] text-mist-300">
            <Link to={`/brands/${p.brand_id}`} className="hover:text-ember-400">
              {d.brand_name}
            </Link>{' '}
            · {PLATFORM_LABELS[p.primary_platform] ?? p.primary_platform} ·{' '}
            {MARKET_LABELS[p.market ?? ''] ?? p.market ?? '未设市场'} ·{' '}
            {BUYER_TYPE_LABELS[p.buyer_type ?? ''] ?? p.buyer_type ?? '未设买家类型'} ·{' '}
            {OBJECTIVE_LABELS[p.objective] ?? p.objective} · {PROJECT_STATUS_LABELS[p.status] ?? p.status}
          </p>
        </div>
        <div className="text-right text-[12.5px]">
          {current ? (
            <p className="text-moss-400">正式策略 v{current.version}</p>
          ) : latestDraft ? (
            <p className="text-gold-400">策略草稿 v{latestDraft.version} 待批准</p>
          ) : d.brand_dna_version ? (
            <p className="text-mist-300">尚未生成策略（品牌基因 v{d.brand_dna_version} 已就绪）</p>
          ) : (
            <p className="text-ember-400">品牌还没有正式品牌基因，先完成品牌基因</p>
          )}
          <p className="mt-1 text-fg-muted">
            {d.strategies_count} 个策略版本 · {d.pillars_count} 个支柱
          </p>
        </div>
      </header>

      <div className="mb-5 flex gap-1 rounded-md border border-ink-700 p-0.5 text-[13px]">
        {TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={cx('rounded px-3 py-1.5', tab === t.key ? 'bg-ink-700 text-mist-100' : 'text-fg-muted hover:text-mist-300')}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'overview' ? (
        <OverviewTab detail={d} onStartPlan={(text) => { setInstruction(text); startPlan.mutate() }} starting={startPlan.isPending} startError={startPlan.error} />
      ) : null}

      {tab === 'strategy' ? (
        <StrategyTab
          ws={ws}
          projectId={projectId!}
          detail={d}
          strategies={strategies.data?.items ?? []}
          selectedDraft={latestDraft}
          onChanged={refreshAll}
          onStartPlan={() => { setTab('plans') }}
        />
      ) : null}

      {tab === 'topics' ? <TopicsTab projectId={projectId!} detail={d} /> : null}

      {tab === 'pillars' ? (
        <PillarList pillars={pillars.data?.items ?? []} loading={pillars.isLoading} />
      ) : null}

      {tab === 'plans' ? (
        <div className="space-y-4">
          <Card className="p-4">
            <p className="text-[13px] text-mist-200">通过计划执行多智能体协作</p>
            <p className="mt-1 text-[12px] leading-relaxed text-fg-muted">
              计划包含「检索研究（无检索则跳过）→ 生成策略 → 策略质检」三步。你必须先批准计划，任何一步都不会自动执行。
            </p>
            <div className="mt-3 flex gap-2">
              <input
                className="flex-1 rounded border border-ink-600 bg-ink-950/60 px-3 py-2 text-[13px] text-mist-100 outline-none placeholder:text-fg-muted"
                placeholder="补充要求（可选）：例如「重点打试衣痛点」"
                value={instruction}
                onChange={(e) => setInstruction(e.target.value)}
              />
              <Button onClick={() => startPlan.mutate()} loading={startPlan.isPending}>
                发起新计划
              </Button>
            </div>
            {startPlan.isError ? <p className="mt-2 text-[12px] text-ember-400">{(startPlan.error as Error).message}</p> : null}
            {(plans.data?.items.length ?? 0) > 1 ? (
              // 16 个历史计划铺成一片时，看不出哪个是刚跑完的。
              // 默认只给最近 4 个 + 所有待批准的，其余折叠。
              <PlanPicker
                plans={plans.data?.items ?? []}
                value={planId}
                onChange={setPlanId}
              />
            ) : null}
          </Card>

          {plan.isLoading ? <Skeleton className="h-40" /> : null}
          {plan.isError ? <ErrorState error={plan.error} /> : null}
          {plan.data ? (
            <PlanGraph
              data={plan.data}
              onApprove={() => approvePlan.mutate(plan.data!.plan.id)}
              onResume={() => resumePlan.mutate(plan.data!.plan.id)}
              onRevision={(note) => revisePlan.mutate({ id: plan.data!.plan.id, note })}
              approving={approvePlan.isPending}
              resuming={resumePlan.isPending}
              revising={revisePlan.isPending}
              error={(approvePlan.error ?? resumePlan.error ?? revisePlan.error) as Error | null}
              onOpenStrategy={() => setTab('strategy')}
            />
          ) : null}
        </div>
      ) : null}
    </div>
  )
}

function PillarList({ pillars, loading }: { pillars: Pillar[]; loading: boolean }) {
  if (loading) return <Skeleton className="h-40" />
  if (pillars.length === 0) {
    return (
      <Card className="p-8 text-center text-[13px] text-mist-300">
        还没有内容支柱。批准一份策略后，策略里的支柱会自动成为这里可管理的实体。
      </Card>
    )
  }
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {pillars.map((p) => (
        <Card key={p.id} className="p-5">
          <div className="flex items-start justify-between gap-2">
            <p className="font-display text-[17px] text-mist-100">{p.name}</p>
            <StatusPill status="succeeded" label={OBJECTIVE_LABELS[p.objective_code] ?? p.objective_code} />
          </div>
          <p className="mt-1 text-[11px] text-fg-muted" title={`支柱标识：${p.key}`}>支柱标识</p>
          <p className="mt-2 text-[13px] leading-relaxed text-mist-300">{p.description}</p>
          <p className="mt-2 text-[12px] text-fg-muted">对谁：{p.target_audience}</p>
          <p className="mt-1 text-[12px] text-fg-muted">格式：{p.formats.join(' / ') || '未指定'}</p>
        </Card>
      ))}
    </div>
  )
}
