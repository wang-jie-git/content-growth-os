import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Button,
  Card,
  ErrorState,
  Skeleton,
  StatusPill,
  formatTime,
  inputClass,
} from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import {
  CONTENT_STATUS_LABELS,
  CONTENT_STATUS_TONE,
  EMPTY_CONTENT,
  NEXT_STATUS,
  type AiActionKind,
  type ContentDetail,
  type ContentJson,
  type ContentVersion,
  type ScriptDiffItem,
  type ScriptVariant,
} from '../../lib/content-types'
import type { PlanDetail } from '../../lib/project-types'
import { ScriptEditor } from './ScriptEditor'
import { ProductionPanel } from './ProductionPanel'
import { PublishPanel } from './PublishPanel'

const TABS = [
  { key: 'script', label: '脚本' },
  { key: 'production', label: '拍摄方案' },
  { key: 'publish', label: '发布' },
  { key: 'versions', label: '版本' },
] as const

export function useContent(ws: string, id: string | undefined) {
  return useQuery({
    queryKey: ['content', ws, id],
    queryFn: () => request<ContentDetail>(`/api/v1/workspaces/${ws}/contents/${id}`),
    enabled: Boolean(id),
  })
}

export function ContentDetailPage({ contentId }: { contentId: string }) {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const [tab, setTab] = useState<(typeof TABS)[number]['key']>('script')
  const [draft, setDraft] = useState(EMPTY_CONTENT)
  const [dirty, setDirty] = useState(false)
  const [summary, setSummary] = useState('')
  // Every AI edit is a proposal: the plan (and, for variants, its output) stays here
  // until the operator approves it. The editor draft never shows unapproved output.
  const [proposal, setProposal] = useState<{ kind: 'script' | 'action' | 'variants'; id: string; title: string } | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [variantError, setVariantError] = useState<string | null>(null)

  const detail = useContent(ws, contentId)
  const versions = useQuery({
    queryKey: ['content-versions', ws, contentId],
    queryFn: () => request<Page<ContentVersion>>(`/api/v1/workspaces/${ws}/contents/${contentId}/versions`),
    enabled: Boolean(contentId),
  })

  useEffect(() => {
    if (detail.data?.current_version && !dirty) setDraft(detail.data.current_version.content_json)
  }, [detail.data?.current_version?.id, detail.data?.current_version, dirty])

  const save = useMutation({
    mutationFn: () =>
      request<ContentVersion>(`/api/v1/workspaces/${ws}/contents/${contentId}/versions`, {
        method: 'POST',
        body: { content_json: draft, change_summary: summary || '手工修改' },
      }),
    onSuccess: () => {
      setDirty(false)
      setSummary('')
      void qc.invalidateQueries({ queryKey: ['content', ws, contentId] })
      void qc.invalidateQueries({ queryKey: ['content-versions', ws, contentId] })
    },
  })

  const generate = useMutation({
    mutationFn: () =>
      request<{ plan: { id: string } }>(`/api/v1/workspaces/${ws}/contents/${contentId}/generate-script`, { method: 'POST' }),
    onSuccess: (d) => setProposal({ kind: 'script', id: d.plan.id, title: '脚本生成' }),
  })

  const approvePlan = useMutation({
    mutationFn: (id: string) => request<unknown>(`/api/v1/workspaces/${ws}/plans/${id}/approve`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['content', ws, contentId] })
      void qc.invalidateQueries({ queryKey: ['content-versions', ws, contentId] })
    },
  })

  const startAiAction = useMutation({
    mutationFn: (body: { action: AiActionKind; instruction?: string; target_section_index?: number }) =>
      request<PlanDetail>(`/api/v1/workspaces/${ws}/contents/${contentId}/ai-action`, { method: 'POST', body }),
    onSuccess: (d) => {
      setActionError(null)
      setProposal({ kind: 'action', id: d.plan.id, title: `脚本优化 · ${d.plan.title}` })
    },
    onError: (e) => setActionError((e as Error).message),
  })

  const variants = useMutation({
    mutationFn: (body: { count?: number; instruction?: string }) =>
      request<PlanDetail>(`/api/v1/workspaces/${ws}/contents/${contentId}/generate-variants`, { method: 'POST', body }),
    onSuccess: (d) => {
      setVariantError(null)
      setProposal({ kind: 'variants', id: d.plan.id, title: '脚本变体' })
    },
    onError: (e) => setVariantError((e as Error).message),
  })

  const setStatus = useMutation({
    mutationFn: (status: string) =>
      request<unknown>(`/api/v1/workspaces/${ws}/contents/${contentId}/status`, { method: 'POST', body: { status } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['content', ws, contentId] }),
  })

  if (detail.isLoading) return <div className="mx-auto max-w-5xl px-8 py-10"><Skeleton className="h-72" /></div>
  if (detail.isError) return <div className="mx-auto max-w-5xl px-8 py-10"><ErrorState error={detail.error} /></div>

  const d = detail.data!
  const c = d.content
  const next = NEXT_STATUS[c.status] ?? []
  const locked = ['published', 'analyzed', 'archived'].includes(c.status)

  return (
    <div className="mx-auto max-w-5xl px-8 py-10">
      <Link to={`/projects/${c.project_id}`} className="text-[12.5px] text-fg-muted hover:text-mist-300">
        ← 返回项目
      </Link>
      <header className="mt-3 mb-5 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-[26px] text-mist-100">{c.title}</h1>
          <p className="mt-1 text-[12.5px] text-mist-300">
            {d.topic_title ? `选题：${d.topic_title} · ` : ''}
            {c.content_type} · {c.platform} · v{d.current_version?.version ?? 0} · {d.versions_count} 个版本
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusPill status={CONTENT_STATUS_TONE[c.status] ?? 'queued'} label={CONTENT_STATUS_LABELS[c.status] ?? c.status} />
          {next.map((n) => (
            <Button key={n.to} size="sm" onClick={() => setStatus.mutate(n.to)} loading={setStatus.isPending}>
              {n.label}
            </Button>
          ))}
        </div>
      </header>

      {setStatus.isError ? (
        <p className="mb-3 rounded border border-ember-500/30 bg-ember-500/5 p-2 text-[12px] text-ember-400">
          {(setStatus.error as Error).message}
        </p>
      ) : null}

      {d.readiness ? <ReadinessBar readiness={d.readiness} /> : null}

      <div className="mt-4 mb-4 flex items-center justify-between gap-3">
        <div className="flex gap-1 rounded-md border border-ink-700 p-0.5 text-[13px]">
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
        <div className="flex items-center gap-2">
          {!locked ? (
            <Button size="sm" variant="outline" onClick={() => generate.mutate()} loading={generate.isPending}>
              AI 生成脚本
            </Button>
          ) : null}
          {!locked ? (
            <Button size="sm" onClick={() => save.mutate()} loading={save.isPending} disabled={!dirty}>
              {dirty ? '保存为新版本' : '已保存'}
            </Button>
          ) : null}
        </div>
      </div>

      {proposal ? (
        <ProposalCard
          ws={ws}
          contentId={contentId}
          proposal={proposal}
          approved={approvePlan.isSuccess}
          approving={approvePlan.isPending}
          error={approvePlan.isError ? (approvePlan.error as Error).message : null}
          onApprove={() => approvePlan.mutate(proposal.id)}
          onDismiss={() => setProposal(null)}
          locked={locked}
        />
      ) : null}

      {tab === 'script' ? (
        <div className="space-y-3">
          {!locked && d.current_version ? (
            <AiActions
              sections={draft.script_sections.map((x) => x.beat || '（未命名分段）')}
              busy={startAiAction.isPending || variants.isPending}
              error={actionError ?? variantError}
              onAction={(action, instruction, targetSectionIndex) =>
                startAiAction.mutate({
                  action,
                  ...(instruction ? { instruction } : {}),
                  ...(targetSectionIndex !== undefined ? { target_section_index: targetSectionIndex } : {}),
                })
              }
              onVariants={(instruction, count) =>
                variants.mutate({ count, ...(instruction ? { instruction } : {}) })
              }
            />
          ) : null}
          {dirty ? (
            <input
              className="w-full rounded border border-ink-600 bg-ink-950/60 px-3 py-2 text-[12.5px] text-mist-100 outline-none placeholder:text-fg-muted"
              placeholder="这次改了什么（会记在版本里）"
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
            />
          ) : null}
          <ScriptEditor
            value={draft}
            readOnly={locked}
            onChange={(next) => {
              setDraft(next)
              setDirty(true)
            }}
          />
        </div>
      ) : tab === 'production' ? (
        <ProductionPanel contentId={contentId} canGenerate={!locked} />
      ) : tab === 'publish' ? (
        <PublishPanel contentId={contentId} />
      ) : (
        <VersionsPanel
          ws={ws}
          contentId={contentId}
          versions={versions.data?.items ?? []}
          currentId={d.current_version?.id ?? null}
          locked={locked}
        />
      )}
    </div>
  )
}

function ReadinessBar({ readiness }: { readiness: ContentDetail['readiness'] }) {
  if (!readiness) return null
  return (
    <Card className={cx('p-3 text-[12.5px]', readiness.ready ? 'border-moss-400/25 bg-moss-400/5' : 'border-gold-400/25 bg-gold-400/5')}>
      <div className="flex flex-wrap items-center gap-3">
        <span className={readiness.ready ? 'text-moss-400' : 'text-gold-400'}>
          {readiness.ready ? '脚本可以进入生产' : '还不能开拍'}
        </span>
        <span className="text-fg-muted">
          {readiness.section_count} 段 · 合计 {readiness.duration}s
        </span>
      </div>
      {readiness.blockers.length > 0 ? (
        <ul className="mt-1 text-ember-400">
          {readiness.blockers.map((b, i) => (
            <li key={i}>✕ {b}</li>
          ))}
        </ul>
      ) : null}
      {readiness.warnings.length > 0 ? (
        <ul className="mt-1 text-gold-400">
          {readiness.warnings.map((w, i) => (
            <li key={i}>⚠ {w}</li>
          ))}
        </ul>
      ) : null}
    </Card>
  )
}

function VersionsPanel({
  ws,
  contentId,
  versions,
  currentId,
  locked,
}: {
  ws: string
  contentId: string
  versions: ContentVersion[]
  currentId: string | null
  locked: boolean
}) {
  const qc = useQueryClient()
  const [selected, setSelected] = useState<string | null>(versions[0]?.id ?? null)
  const [confirming, setConfirming] = useState<string | null>(null)
  const restore = useMutation({
    mutationFn: (versionId: string) =>
      request<ContentVersion>(`/api/v1/workspaces/${ws}/contents/${contentId}/versions/${versionId}/restore`, {
        method: 'POST',
      }),
    onSuccess: (v) => {
      setConfirming(null)
      setSelected(v.id)
      void qc.invalidateQueries({ queryKey: ['content', ws, contentId] })
      void qc.invalidateQueries({ queryKey: ['content-versions', ws, contentId] })
    },
  })
  const diff = useQuery({
    queryKey: ['content-diff', ws, contentId, selected],
    queryFn: () =>
      request<Page<ScriptDiffItem>>(`/api/v1/workspaces/${ws}/contents/${contentId}/versions/${selected}/diff`),
    enabled: Boolean(selected),
  })

  useEffect(() => {
    if (!selected && versions.length) setSelected(versions[0].id)
  }, [versions, selected])

  return (
    <div className="grid gap-4 lg:grid-cols-[240px_1fr]">
      <Card className="divide-y divide-ink-800">
        {versions.map((v) => (
          <button
            key={v.id}
            onClick={() => setSelected(v.id)}
            className={cx(
              'flex w-full items-center justify-between px-3 py-2 text-left text-[12.5px]',
              selected === v.id ? 'bg-ink-800/80 text-mist-100' : 'text-mist-300 hover:bg-ink-800/40',
            )}
          >
            <span>
              v{v.version} · {SOURCE_LABELS[v.source] ?? v.source}
            </span>
            {v.id === currentId ? <span className="text-[10.5px] text-moss-400">当前</span> : null}
          </button>
        ))}
        {versions.length === 0 ? <p className="px-3 py-6 text-[12.5px] text-fg-muted">还没有任何版本。</p> : null}
      </Card>
      <Card className="p-4">
        <p className="text-[12.5px] text-fg-muted">这一版相对上一版改了什么</p>
        {diff.isLoading ? <Skeleton className="mt-2 h-24" /> : null}
        {(diff.data?.items.length ?? 0) === 0 ? (
          <p className="mt-2 text-[12.5px] text-mist-300">无差异（或这是第一版）。</p>
        ) : (
          <div className="mt-2 space-y-2">
            {diff.data?.items.map((item) => (
              <div key={item.key} className="rounded border border-ink-700 p-2.5 text-[12px]">
                <p className="text-mist-200">{item.label}</p>
                <p className="mt-1 whitespace-pre-wrap text-fg-muted line-through">{renderValue(item.before)}</p>
                <p className="whitespace-pre-wrap text-moss-400">{renderValue(item.after)}</p>
              </div>
            ))}
          </div>
        )}
        {versions.length > 0 ? (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11.5px] text-fg-muted">
            <span>
              当前选中：v{versions.find((v) => v.id === selected)?.version ?? '-'} ·{' '}
              {formatTime(versions.find((v) => v.id === selected)?.created_at ?? null)}
            </span>
            {!locked && selected && selected !== currentId ? (
              <Button
                size="sm"
                variant={confirming === selected ? 'danger' : 'outline'}
                loading={restore.isPending}
                onClick={() => {
                  if (confirming === selected) {
                    restore.reset()
                    restore.mutate(selected)
                  } else {
                    setConfirming(selected)
                  }
                }}
              >
                {confirming === selected ? '确认恢复（会新建一版）' : '恢复此版本'}
              </Button>
            ) : null}
          </div>
        ) : null}
        {restore.isError ? (
          <p className="mt-2 text-[12px] text-ember-400">恢复失败：{(restore.error as Error).message}</p>
        ) : null}
        {restore.isSuccess ? (
          <p className="mt-2 text-[12px] text-moss-400">已恢复为新版本 v{restore.data.version}；历史版本保持不变。</p>
        ) : null}
      </Card>
    </div>
  )
}

function renderValue(v: unknown): string {
  if (v === null || v === undefined) return '（空）'
  if (typeof v === 'string') return v || '（空）'
  if (typeof v === 'number') return String(v)
  if (Array.isArray(v)) {
    if (v.length === 0) return '（空）'
    // Sections are the one field where raw JSON is unreadable; render them as a script.
    if (v.every((x) => x && typeof x === 'object' && 'voiceover' in (x as object))) {
      return (v as { beat?: string; seconds?: number; voiceover?: string; visual?: string }[])
        .map((sec, i) => `[${i + 1}] ${sec.beat ?? ''}（${sec.seconds ?? 0}s）\n口播：${sec.voiceover || '（空）'}\n画面：${sec.visual || '（空）'}`)
        .join('\n\n')
    }
    return v
      .map((x) => (typeof x === 'object' && x !== null ? JSON.stringify(x).slice(0, 120) : String(x)))
      .join(' / ')
  }
  return JSON.stringify(v).slice(0, 200)
}

type ProposalState = { kind: 'script' | 'action' | 'variants'; id: string; title: string }

function ProposalCard({
  ws,
  contentId,
  proposal,
  approved,
  approving,
  error,
  onApprove,
  onDismiss,
  locked,
}: {
  ws: string
  contentId: string
  proposal: ProposalState
  approved: boolean
  approving: boolean
  error: string | null
  onApprove: () => void
  onDismiss: () => void
  locked: boolean
}) {
  // Approval is the only trigger that calls the model; before that, nothing has run.
  const detail = useQuery({
    queryKey: ['content-proposal', ws, contentId, proposal.id],
    queryFn: () => request<PlanDetail>(`/api/v1/workspaces/${ws}/plans/${proposal.id}`),
    refetchInterval: (q) => {
      const status = q.state.data?.plan.status
      return approved && status !== 'succeeded' && status !== 'failed' ? 1500 : false
    },
  })
  const node = detail.data?.nodes[0] ?? null
  const variants = proposal.kind === 'variants' ? extractVariants(node?.output_json ?? null) : []
  const isVariants = proposal.kind === 'variants'

  return (
    <Card className="mb-4 space-y-3 p-4 text-[12.5px]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-mist-100">{proposal.title}</p>
          <p className="mt-0.5 text-[11.5px] text-fg-muted">
            {approved
              ? '计划已批准，下面是模型这次真实运行的结果。'
              : '这是提案。批准前不会调用模型，也不会改动当前版本。'}
          </p>
        </div>
        <div className="flex gap-2">
          {!approved && !locked ? (
            <Button size="sm" loading={approving} onClick={onApprove}>
              {isVariants ? '批准并生成变体' : '批准并执行'}
            </Button>
          ) : null}
          {!approving ? (
            <Button size="sm" variant="ghost" onClick={onDismiss}>
              关闭
            </Button>
          ) : null}
        </div>
      </div>
      {detail.isLoading ? <Skeleton className="h-16" /> : null}
      {detail.isError ? <ErrorState error={detail.error} onRetry={() => void detail.refetch()} /> : null}
      {error ? <p className="text-ember-400">{error}</p> : null}
      {approved && node && ['failed', 'skipped', 'cancelled'].includes(node.status) ? (
        <p className="rounded border border-ember-500/30 bg-ember-500/5 p-2 text-ember-400">
          这次没有产出：{node.error_message ?? node.skipped_reason ?? node.status}
        </p>
      ) : null}
      {approved && node && ['running', 'queued'].includes(node.status) ? (
        <p className="text-gold-400">模型正在运行，完成后自动刷新。</p>
      ) : null}
      {approved && node?.status === 'succeeded' && !isVariants ? (
        <p className="text-moss-400">已生成新版本，当前脚本和版本列表已更新。</p>
      ) : null}
      {approved && isVariants && node?.status === 'succeeded' ? (
        <VariantList ws={ws} contentId={contentId} variants={variants} />
      ) : null}
    </Card>
  )
}

function VariantList({ ws, contentId, variants }: { ws: string; contentId: string; variants: ScriptVariant[] }) {
  const qc = useQueryClient()
  const { data: content, isLoading: contentLoading } = useQuery({
    queryKey: ['content', ws, contentId],
    queryFn: () => request<ContentDetail>(`/api/v1/workspaces/${ws}/contents/${contentId}`),
  })
  const [adopting, setAdopting] = useState<number | null>(null)
  const [adoptError, setAdoptError] = useState<string | null>(null)
  const adopt = useMutation({
    mutationFn: (index: number) => {
      if (!content) throw new Error('当前版本还没加载完成，请稍后再试')
      const v = variants[index]
      return request<ContentVersion>(`/api/v1/workspaces/${ws}/contents/${contentId}/versions`, {
        method: 'POST',
        // A variant is only a proposal until the operator explicitly turns it into a version.
        body: {
          content_json: variantToContent(v, content?.current_version?.content_json ?? null),
          change_summary: `采用变体：${v.label}`,
        },
      })
    },
    onSuccess: () => {
      setAdopting(null)
      void qc.invalidateQueries({ queryKey: ['content', ws, contentId] })
      void qc.invalidateQueries({ queryKey: ['content-versions', ws, contentId] })
    },
    onError: (e) => {
      setAdopting(null)
      setAdoptError((e as Error).message)
    },
  })
  if (variants.length === 0) {
    return <p className="text-fg-muted">这次输出没有可展示的变体字段，请到任务详情查看原始结果。</p>
  }
  return (
    <div className="space-y-2">
      {variants.map((v, i) => (
        <div key={`${v.label}-${i}`} className="rounded-lg border border-ink-700 p-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <p className="font-medium text-mist-100">{v.label}</p>
              <p className="mt-0.5 text-fg-muted">角度：{v.angle}</p>
            </div>
            <Button size="sm" variant="outline" loading={adopt.isPending && adopting === i} onClick={() => { adopt.reset(); setAdoptError(null); setAdopting(i); adopt.mutate(i) }}>
              采用为新版本
            </Button>
          </div>
          <p className="mt-2 text-mist-200">钩子：{v.hook}</p>
          <ol className="mt-1.5 space-y-1 text-[11.5px] text-mist-300">
            {v.script_sections.map((section, j) => (
              <li key={j}>
                [{j + 1}] {section.beat}（{section.seconds}s）口播：{section.voiceover || '（空）'} · 画面：{section.visual || '（空）'}
              </li>
            ))}
          </ol>
          <p className="mt-1.5 text-fg-muted">CTA：{v.cta || '（空）'} · 备注：{v.notes || '（空）'}</p>
        </div>
      ))}
      {contentLoading ? <p className="text-[11.5px] text-fg-muted">正在读取当前脚本，读取完成后才能采用变体…</p> : null}
      {adopt.isSuccess ? <p className="text-moss-400">已采用为新版本 v{adopt.data.version}。</p> : null}
      {adoptError ? <p className="text-ember-400">采用失败：{adoptError}</p> : null}
    </div>
  )
}

const SOURCE_LABELS: Record<string, string> = {
  ai: 'AI',
  topic: '选题',
  restore: '恢复',
  manual: '手工',
}

const ACTIONS: { key: AiActionKind; label: string; hint: string }[] = [
  { key: 'strengthen_hook', label: '加强钩子', hint: '前 3 秒要具体、有反差' },
  { key: 'shorten', label: '缩短', hint: '压缩到另一个目标时长内（在此填写秒数即可）' },
  { key: 'rewrite_cta', label: '重写 CTA', hint: '例如：改成私信「量体」预约到店' },
  { key: 'add_evidence_placeholder', label: '补证据占位符', hint: '不确定的事实明确标成 ⟦待补：…⟧' },
  { key: 'change_tone', label: '换语气', hint: '例如：更口语、更克制' },
]

function AiActions({
  sections,
  busy,
  error,
  onAction,
  onVariants,
}: {
  sections: string[]
  busy: boolean
  error: string | null
  onAction: (action: AiActionKind, instruction?: string, targetSectionIndex?: number) => void
  onVariants: (instruction?: string, count?: number) => void
}) {
  const [instruction, setInstruction] = useState('')
  const [sectionIndex, setSectionIndex] = useState(0)
  const [variantNote, setVariantNote] = useState('')
  const [variantCount, setVariantCount] = useState(3)
  const text = instruction.trim() || undefined
  const variantsHint = variantNote.trim() || undefined
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-[13px] text-mist-100">局部 AI 优化</p>
          <p className="mt-0.5 text-[11.5px] text-fg-muted">
            每次只做一个动作；会先出提案，批准后才写新版本。原有版本永远不会被覆盖。
          </p>
        </div>
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5">
        {ACTIONS.map((a) => (
          <Button key={a.key} size="sm" variant="outline" disabled={busy} onClick={() => onAction(a.key, text)} title={a.hint}>
            {a.label}
          </Button>
        ))}
      </div>
      <div className="mt-3 grid gap-2 sm:grid-cols-[180px_1fr]">
        <select className={inputClass} value={sectionIndex} onChange={(e) => setSectionIndex(Number(e.target.value))} disabled={busy}>
          {sections.map((label, i) => (
            <option key={i} value={i}>
              第 {i + 1} 段：{label}
            </option>
          ))}
        </select>
        <input
          className={inputClass}
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
          placeholder="可选的补充要求，例如：只说臀腰差，别用行业黑话"
          disabled={busy}
        />
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5">
        <Button size="sm" disabled={busy || sections.length === 0} onClick={() => onAction('rewrite_section', text, sectionIndex)}>
          重写选中分段
        </Button>
        <select
          className={`${inputClass} w-auto`}
          value={variantCount}
          onChange={(e) => setVariantCount(Number(e.target.value))}
          disabled={busy}
        >
          {[2, 3, 4].map((n) => (
            <option key={n} value={n}>
              {n} 个变体
            </option>
          ))}
        </select>
        <Button size="sm" disabled={busy} onClick={() => onVariants(variantsHint, variantCount)}>
          生成脚本变体
        </Button>
        <input
          className={`${inputClass} max-w-sm`}
          value={variantNote}
          onChange={(e) => setVariantNote(e.target.value)}
          placeholder="变体要求（可选）：不同开场钩子"
          disabled={busy}
        />
      </div>
      {sections.length === 0 ? (
        <p className="mt-2 text-[11.5px] text-gold-400">当前脚本还没有分段；先保存脚本或生成脚本后再做局部优化。</p>
      ) : null}
      {busy ? <p className="mt-2 text-[11.5px] text-gold-400">正在创建提案，不会立刻改动脚本…</p> : null}
      {error ? <p className="mt-2 text-[12px] text-ember-400">{error}</p> : null}
    </Card>
  )
}

function extractVariants(output: Record<string, unknown> | null): ScriptVariant[] {
  const raw = output?.variants
  if (!Array.isArray(raw)) return []
  return raw
    .filter((x): x is Record<string, unknown> => Boolean(x) && typeof x === 'object')
    .map((x) => ({
      label: String(x.label ?? '未命名变体'),
      angle: String(x.angle ?? ''),
      title: String(x.title ?? ''),
      hook: String(x.hook ?? ''),
      script_sections: Array.isArray(x.script_sections) ? (x.script_sections as ScriptVariant['script_sections']) : [],
      cta: String(x.cta ?? ''),
      notes: String(x.notes ?? ''),
    }))
}

function variantToContent(v: ScriptVariant, previous: ContentJson | null): Record<string, unknown> {
  // The variant schema deliberately carries only comparison fields. Keep caption, hashtags
  // and other copy the variant did not propose instead of wiping them.
  const prev = previous as Partial<ContentJson> | null
  return {
    ...(previous ?? {}),
    title: v.title,
    hook: v.hook,
    outline: v.script_sections.map((s) => s.beat),
    script_sections: v.script_sections,
    voiceover: v.script_sections.map((s) => s.voiceover).filter(Boolean).join(''),
    on_screen_text: v.script_sections.map((s) => s.on_screen_text).filter(Boolean),
    caption: prev?.caption ?? '',
    hashtags: prev?.hashtags ?? [],
    cta: v.cta,
    notes: v.notes,
    target_duration_seconds: v.script_sections.reduce((sum, s) => sum + (Number(s.seconds) || 0), 0),
  }
}
