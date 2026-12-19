import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { createPortal } from 'react-dom'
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
import { useAuth, useWorkspaceId } from '../../lib/auth'
import { beatLabel, contentTypeLabel } from '../../lib/labels'
import {
  CONTENT_STATUS_LABELS,
  CONTENT_STATUS_TONE,
  EMPTY_CONTENT,
  NEXT_STATUS,
  type AiActionKind,
  type ContentDetail,
  type ContentJson,
  type ContentVersion,
  type Review,
  type ReviewDecision,
  type ReviewList,
  type ReviewType,
  type ScriptDiffItem,
  type ScriptVariant,
  REVIEW_DECISION_LABELS,
} from '../../lib/content-types'
import type { PlanDetail } from '../../lib/project-types'
import { ScriptEditor } from './ScriptEditor'
import { DRAFT_SHAPE_LABELS, DRAFT_SHAPES, type DraftShape } from './script-shapes'
import { ProductionPanel } from './ProductionPanel'
import { PublishPanel } from './PublishPanel'
import { StaleNotice } from '../../components/StaleNotice'
import { CONTENT_DETAIL_TABS } from './content-tabs'
import { indexByObject, useStaleMarks } from '../../lib/staleness'

export function useContent(ws: string, id: string | undefined) {
  return useQuery({
    queryKey: ['content', ws, id],
    queryFn: () => request<ContentDetail>(`/api/v1/workspaces/${ws}/contents/${id}`),
    enabled: Boolean(id),
  })
}

export function ContentDetailPage({ contentId }: { contentId: string }) {
  const ws = useWorkspaceId()
  const staleQuery = useStaleMarks(ws)
  const { workspace } = useAuth()
  const canEdit = Boolean(workspace && workspace.role !== 'viewer')
  const qc = useQueryClient()
  const [tab, setTab] = useState<(typeof CONTENT_DETAIL_TABS)[number]['key']>('script')
  const [draft, setDraft] = useState(EMPTY_CONTENT)
  const [dirty, setDirty] = useState(false)
  const [summary, setSummary] = useState('')
  // Every AI edit is a proposal: the plan (and, for variants, its output) stays here
  // until the operator approves it. The editor draft never shows unapproved output.
  const [proposal, setProposal] = useState<ProposalState | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [variantError, setVariantError] = useState<string | null>(null)
  const [draftShape, setDraftShape] = useState<DraftShape | null>(null)
  const [savedVersionId, setSavedVersionId] = useState<string | null>(null)

  const reviews = useQuery({
    queryKey: ['reviews', ws, contentId],
    queryFn: () => request<ReviewList>(`/api/v1/workspaces/${ws}/contents/${contentId}/reviews?limit=100`),
    enabled: Boolean(contentId),
  })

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
    onSuccess: (v) => {
      setDirty(false)
      setSummary('')
      setSavedVersionId(v.id)
      setTab('versions')
      void qc.invalidateQueries({ queryKey: ['content', ws, contentId] })
      void qc.invalidateQueries({ queryKey: ['content-versions', ws, contentId] })
      void qc.invalidateQueries({ queryKey: ['reviews', ws, contentId] })
    },
  })

  const settleProposal = useCallback(() => {
    void qc.invalidateQueries({ queryKey: ['content-proposal', ws, contentId] })
    void qc.invalidateQueries({ queryKey: ['reviews', ws, contentId] })
    void qc.invalidateQueries({ queryKey: ['readiness', ws, contentId] })
  }, [qc, ws, contentId])

  const approvePlan = useMutation({
    mutationFn: ({ id }: { id: string }) => request<unknown>(`/api/v1/workspaces/${ws}/plans/${id}/approve`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['content', ws, contentId] })
      void qc.invalidateQueries({ queryKey: ['content-versions', ws, contentId] })
      void qc.invalidateQueries({ queryKey: ['reviews', ws, contentId] })
    },
  })

  const generate = useMutation({
    mutationFn: (body: { platform: string; content_type: string; script_mode: string }) =>
      request<{ plan: { id: string } }>(`/api/v1/workspaces/${ws}/contents/${contentId}/generate-script`, {
        method: 'POST',
        body,
      }),
    onSuccess: (d) => {
      approvePlan.reset()
      setProposal({ kind: 'script', id: d.plan.id, title: '脚本生成' })
    },
  })

  const startAiAction = useMutation({
    mutationFn: (body: { action: AiActionKind; instruction?: string; target_section_index?: number }) =>
      request<PlanDetail>(`/api/v1/workspaces/${ws}/contents/${contentId}/ai-action`, { method: 'POST', body }),
    onSuccess: (d) => {
      setActionError(null)
      approvePlan.reset()
      setProposal({ kind: 'action', id: d.plan.id, title: `脚本优化 · ${d.plan.title}` })
    },
    onError: (e) => setActionError((e as Error).message),
  })

  const variants = useMutation({
    mutationFn: (body: { count?: number; instruction?: string }) =>
      request<PlanDetail>(`/api/v1/workspaces/${ws}/contents/${contentId}/generate-variants`, { method: 'POST', body }),
    onSuccess: (d) => {
      setVariantError(null)
      approvePlan.reset()
      setProposal({ kind: 'variants', id: d.plan.id, title: '脚本变体' })
    },
    onError: (e) => setVariantError((e as Error).message),
  })

  const setStatus = useMutation({
    mutationFn: (status: string) =>
      request<unknown>(`/api/v1/workspaces/${ws}/contents/${contentId}/status`, { method: 'POST', body: { status } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['content', ws, contentId] })
      void qc.invalidateQueries({ queryKey: ['reviews', ws, contentId] })
    },
  })

  if (detail.isLoading) return <div className="mx-auto max-w-5xl px-8 py-10"><Skeleton className="h-72" /></div>
  if (detail.isError) return <div className="mx-auto max-w-5xl px-8 py-10"><ErrorState error={detail.error} /></div>

  const d = detail.data!
  const c = d.content
  const effectiveShape: DraftShape = draftShape ?? (c.content_type === 'carousel' || c.content_type === 'article' || c.content_type === 'post' ? c.content_type : 'short_video')
  const isTimedVideo = c.content_type === 'short_video' || c.content_type === 'live_outline'
  const next = (NEXT_STATUS[c.status] ?? []).map((n) => {
    if (n.to === 'production_ready' && !isTimedVideo) return { ...n, label: '制作完成' }
    return n
  })
  const locked = ['published', 'analyzed', 'archived'].includes(c.status)
  const approvalReady = Boolean(reviews.data?.summary.approval_ready)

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
            {contentTypeLabel(c.content_type)} · {c.platform} · v{d.current_version?.version ?? 0} · {d.versions_count} 个版本
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusPill status={CONTENT_STATUS_TONE[c.status] ?? 'queued'} label={CONTENT_STATUS_LABELS[c.status] ?? c.status} />
          {next.map((n) => {
            const approvalBlocked = n.to === 'approved' && !approvalReady
            return (
              <Button
                key={n.to}
                size="sm"
                variant={n.to === 'approved' ? 'outline' : 'primary'}
                onClick={() => {
                  if (n.to === 'approved') setTab('reviews')
                  setStatus.mutate(n.to)
                }}
                loading={setStatus.isPending}
                disabled={approvalBlocked}
                title={approvalBlocked ? reviews.data?.summary.approval_blockers[0] ?? '正在读取审核状态' : undefined}
              >
                {n.label}
              </Button>
            )
          })}
        </div>
      </header>

      {setStatus.isError ? (
        <p className="mb-3 rounded border border-ember-500/30 bg-ember-500/5 p-2 text-[12px] text-ember-400">
          {(setStatus.error as Error).message}
        </p>
      ) : null}
      {c.status === 'review' && !approvalReady ? (
        <p className="mb-3 rounded border border-gold-400/25 bg-gold-400/5 p-2 text-[12px] text-gold-400">
          批准按钮已锁定：{reviews.data?.summary.approval_blockers[0] ?? '正在读取当前版本审核状态…'}。请在「审核」标签处理。
        </p>
      ) : null}

      <StaleNotice
        marks={indexByObject(staleQuery.data).get(contentId) ?? []}
        ws={ws}
        onCleared={() => {
          void staleQuery.refetch()
          void detail.refetch()
        }}
      />

      {d.readiness ? <ReadinessBar readiness={d.readiness} contentType={c.content_type} /> : null}

      <div className="mt-4 mb-4 flex items-center justify-between gap-3">
        <div className="flex gap-1 rounded-md border border-ink-700 p-0.5 text-[13px]">
          {CONTENT_DETAIL_TABS.map((t) => (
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
            <label className="flex items-center gap-2 text-[12px] text-fg-muted">
              脚本形态
              <select
                aria-label="脚本形态"
                className="rounded border border-ink-600 bg-ink-950/60 px-2 py-1.5 text-[12.5px] text-mist-100 outline-none"
                value={effectiveShape}
                onChange={(e) => setDraftShape(e.target.value as DraftShape)}
              >
                {DRAFT_SHAPES.map((shape) => (
                  <option key={shape} value={shape}>{DRAFT_SHAPE_LABELS[shape]}</option>
                ))}
              </select>
            </label>
          ) : null}
          {!locked ? (
            <Button
              size="sm"
              variant="outline"
              onClick={() => generate.mutate({ platform: c.platform, content_type: effectiveShape, script_mode: effectiveShape })}
              loading={generate.isPending}
            >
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
          onApprove={() => approvePlan.mutate({ id: proposal.id })}
          onDismiss={() => setProposal(null)}
          locked={locked}
          onReviewsSettled={settleProposal}
        />
      ) : null}

      {tab === 'script' ? (
        <div className="space-y-3">
          {!locked && d.current_version ? (
            <AiActions
              sections={draft.script_sections.map((x) => beatLabel(x.beat) || '（未命名分段）')}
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
            shape={effectiveShape}
            readOnly={locked}
            onChange={(next) => {
              setDraft(next)
              setDirty(true)
            }}
          />
        </div>
      ) : tab === 'production' ? (
        <ProductionPanel contentId={contentId} canGenerate={!locked} contentType={c.content_type} />
      ) : tab === 'publish' ? (
        <PublishPanel
          contentId={contentId}
          platform={c.platform}
          onPlatformCopyPlan={(id) => {
            approvePlan.reset()
            setProposal({ kind: 'platform', id, title: '平台格式提案' })
          }}
        />
      ) : tab === 'reviews' ? (
        <ReviewPanel
          ws={ws}
          contentId={contentId}
          currentVersion={d.current_version}
          reviews={reviews.data}
          loading={reviews.isLoading}
          error={reviews.isError ? (reviews.error as Error) : null}
          canEdit={canEdit && !locked}
          proposal={proposal?.kind === 'audit' ? proposal : null}
          onProposal={(p) => {
            approvePlan.reset()
            setProposal(p)
          }}
          onDismissProposal={() => setProposal(null)}
          onApprovePlan={(id) => approvePlan.mutate({ id })}
          approvingPlan={approvePlan.isPending}
          planApproved={approvePlan.isSuccess}
          planError={approvePlan.isError ? (approvePlan.error as Error).message : null}
        />
      ) : (
        <VersionsPanel
          ws={ws}
          contentId={contentId}
          versions={versions.data?.items ?? []}
          currentId={d.current_version?.id ?? null}
          focusVersionId={savedVersionId}
          savedVersionId={savedVersionId}
          locked={locked}
        />
      )}
    </div>
  )
}

function ReadinessBar({ readiness, contentType }: { readiness: ContentDetail['readiness']; contentType: string }) {
  if (!readiness) return null
  const timed = contentType === 'short_video' || contentType === 'live_outline'
  return (
    <Card className={cx('p-3 text-[12.5px]', readiness.ready ? 'border-moss-400/25 bg-moss-400/5' : 'border-gold-400/25 bg-gold-400/5')}>
      <div className="flex flex-wrap items-center gap-3">
        <span className={readiness.ready ? 'text-moss-400' : 'text-gold-400'}>
          {readiness.ready ? (timed ? '脚本可以进入生产' : '草稿完整') : (timed ? '还不能开拍' : '草稿还不完整')}
        </span>
        <span className="text-fg-muted">
          {readiness.section_count} 段{timed ? ` · 合计 ${readiness.duration}s` : ''}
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


function sectionImageCount(contentJson: ContentJson): number {
  return (contentJson.script_sections ?? []).reduce((sum, section) => sum + (section.images?.length ?? 0), 0)
}

function VersionsPanel({
  ws,
  contentId,
  versions,
  currentId,
  focusVersionId,
  savedVersionId,
  locked,
}: {
  ws: string
  contentId: string
  versions: ContentVersion[]
  currentId: string | null
  focusVersionId: string | null
  savedVersionId: string | null
  locked: boolean
}) {
  const qc = useQueryClient()
  const [selected, setSelected] = useState<string | null>(focusVersionId ?? versions[0]?.id ?? null)
  const [detailOpen, setDetailOpen] = useState(false)
  const [confirming, setConfirming] = useState<string | null>(null)
  const restore = useMutation({
    mutationFn: (versionId: string) =>
      request<ContentVersion>(`/api/v1/workspaces/${ws}/contents/${contentId}/versions/${versionId}/restore`, {
        method: 'POST',
      }),
    onSuccess: (v) => {
      setConfirming(null)
      setSelected(v.id)
      setDetailOpen(false)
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
  const selectedVersion = versions.find((v) => v.id === selected) ?? null

  useEffect(() => {
    if (focusVersionId) setSelected(focusVersionId)
  }, [focusVersionId])

  useEffect(() => {
    if (!selected && versions.length) setSelected(versions[0].id)
  }, [versions, selected])

  return (
    <div className="grid gap-4 lg:grid-cols-[240px_1fr]">
      <Card className="divide-y divide-ink-800">
        {versions.map((v) => {
          const imageCount = sectionImageCount(v.content_json)
          return (
            <button
              key={v.id}
              onClick={() => {
                setSelected(v.id)
                setDetailOpen(true)
              }}
              className={cx(
                'block w-full px-3 py-2 text-left text-[12.5px]',
                selected === v.id ? 'bg-ink-800/80 text-mist-100' : 'text-mist-300 hover:bg-ink-800/40',
              )}
            >
              <span className="flex items-center justify-between gap-2">
                <span>v{v.version} · {SOURCE_LABELS[v.source] ?? v.source}</span>
                <span className="text-[10.5px] text-fg-muted">{formatTime(v.created_at)}</span>
              </span>
              <span className="mt-1 block truncate text-[11.5px] opacity-80">{v.change_summary || '未填写修改说明'}</span>
              <span className="mt-1 flex flex-wrap items-center gap-2 text-[10.5px]">
                {v.id === currentId ? <span className="text-moss-400">当前</span> : null}
                {v.id === savedVersionId ? <span className="text-gold-400">刚保存</span> : null}
                {imageCount > 0 ? <span className="text-moss-400">含图片 {imageCount} 张</span> : null}
              </span>
            </button>
          )
        })}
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
      {typeof document !== 'undefined' && detailOpen && selectedVersion
        ? createPortal(
            // 弹窗必须挂到 body：主内容区是 z-10 的独立层叠上下文，sidebar 是 z-20，
            // 不 portal 出去的话 z-50 仍被压在 sidebar 下面，看起来像菜单浮在弹窗上。
            <div
              className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-6"
          role="dialog"
          aria-modal="true"
          aria-label={`版本 v${selectedVersion.version} 详情`}
          onClick={() => {
            setDetailOpen(false)
            setConfirming(null)
          }}
        >
          <div
            className="flex max-h-[90vh] w-full max-w-5xl flex-col overflow-hidden rounded-lg border border-ink-700 bg-ink-900"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-4 border-b border-ink-700 px-5 py-4">
              <div className="min-w-0">
                <p className="text-[15px] text-mist-100">
                  v{selectedVersion.version} · {SOURCE_LABELS[selectedVersion.source] ?? selectedVersion.source}
                </p>
                <p className="mt-1 text-[11.5px] text-fg-muted">{formatTime(selectedVersion.created_at)}</p>
                <p className="mt-2 whitespace-pre-wrap text-[12.5px] text-mist-300">
                  {selectedVersion.change_summary || '未填写修改说明'}
                </p>
                <div className="mt-2 flex flex-wrap gap-3 text-[11px]">
                  {selectedVersion.id === currentId ? <span className="text-moss-400">当前</span> : null}
                  {selectedVersion.id === savedVersionId ? <span className="text-gold-400">刚保存</span> : null}
                  {sectionImageCount(selectedVersion.content_json) > 0 ? (
                    <span className="text-moss-400">含图片 {sectionImageCount(selectedVersion.content_json)} 张</span>
                  ) : null}
                </div>
              </div>
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  setDetailOpen(false)
                  setConfirming(null)
                }}
              >
                关闭
              </Button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
              <p className="text-[12.5px] text-fg-muted">这一版相对上一版改了什么</p>
              {diff.isLoading ? <Skeleton className="mt-2 h-24" /> : null}
              {(diff.data?.items.length ?? 0) === 0 ? (
                <p className="mt-2 text-[12.5px] text-mist-300">无差异（或这是第一版）。</p>
              ) : (
                <div className="mt-2 space-y-2">
                  {diff.data?.items.map((item) => (
                    <div key={item.key} className="rounded border border-ink-700 p-3 text-[12px]">
                      <p className="text-mist-200">{item.label}</p>
                      <p className="mt-1 whitespace-pre-wrap text-fg-muted line-through">{renderValue(item.before)}</p>
                      <p className="whitespace-pre-wrap text-moss-400">{renderValue(item.after)}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
            {!locked && selectedVersion.id !== currentId ? (
              <div className="flex flex-wrap items-center justify-end gap-2 border-t border-ink-700 px-5 py-3">
                <Button
                  size="sm"
                  variant={confirming === selectedVersion.id ? 'danger' : 'outline'}
                  loading={restore.isPending}
                  onClick={() => {
                    if (confirming === selectedVersion.id) {
                      restore.reset()
                      restore.mutate(selectedVersion.id)
                    } else {
                      setConfirming(selectedVersion.id)
                    }
                  }}
                >
                  {confirming === selectedVersion.id ? '确认恢复（会新建一版）' : '恢复此版本'}
                </Button>
              </div>
            ) : null}
            {restore.isError ? (
              <p className="px-5 pb-3 text-[12px] text-ember-400">恢复失败：{(restore.error as Error).message}</p>
            ) : null}
            {restore.isSuccess ? (
              <p className="px-5 pb-3 text-[12px] text-moss-400">
                已恢复为新版本 v{restore.data.version}；历史版本保持不变。
              </p>
            ) : null}
          </div>
        </div>,
        document.body,
      )
        : null}
    </div>
  )
}

function ReviewPanel({
  ws,
  contentId,
  currentVersion,
  reviews,
  loading,
  error,
  canEdit,
  proposal,
  onProposal,
  onDismissProposal,
  onApprovePlan,
  approvingPlan,
  planApproved,
  planError,
}: {
  ws: string
  contentId: string
  currentVersion: ContentVersion | null
  reviews: ReviewList | undefined
  loading: boolean
  error: Error | null
  canEdit: boolean
  proposal: ProposalState | null
  onProposal: (p: ProposalState) => void
  onDismissProposal: () => void
  onApprovePlan: (id: string) => void
  approvingPlan: boolean
  planApproved: boolean
  planError: string | null
}) {
  const qc = useQueryClient()
  const [decision, setDecision] = useState<ReviewDecision>('approved')
  const [reviewType, setReviewType] = useState<ReviewType>('quality')
  const [score, setScore] = useState('')
  const [findings, setFindings] = useState('')
  const [notes, setNotes] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [auditError, setAuditError] = useState<string | null>(null)

  const invalidateReviews = () => {
    void qc.invalidateQueries({ queryKey: ['reviews', ws, contentId] })
    void qc.invalidateQueries({ queryKey: ['content', ws, contentId] })
  }
  const record = useMutation({
    mutationFn: () => {
      if (!currentVersion) throw new Error('内容还没有脚本版本，无法记录审核')
      const numericScore = score === '' ? null : Number(score)
      if (numericScore !== null && (!Number.isFinite(numericScore) || numericScore < 0 || numericScore > 5))
        throw new Error('评分必须在 0–5 之间')
      return request<Review>(`/api/v1/workspaces/${ws}/contents/${contentId}/reviews`, {
        method: 'POST',
        body: {
          decision,
          review_type: reviewType,
          version_id: currentVersion.id,
          score: numericScore,
          findings: findings
            .split('\n')
            .map((x) => x.trim())
            .filter(Boolean),
          notes: notes.trim() || null,
        },
      })
    },
    onSuccess: () => {
      setFormError(null)
      setFindings('')
      setNotes('')
      setScore('')
      invalidateReviews()
    },
    onError: (e) => setFormError((e as Error).message),
  })
  const requestAudit = useMutation({
    mutationFn: () =>
      request<PlanDetail>(`/api/v1/workspaces/${ws}/contents/${contentId}/script-review`, { method: 'POST' }),
    onSuccess: (d) => {
      setAuditError(null)
      onProposal({ kind: 'audit', id: d.plan.id, title: '脚本质检提案' })
    },
    onError: (e) => setAuditError((e as Error).message),
  })

  if (loading) return <Skeleton className="h-48" />
  if (error) return <ErrorState error={error} />
  if (!reviews) return <Card className="p-4 text-[12.5px] text-fg-muted">还没有读取到审核记录。</Card>

  const summary = reviews.summary
  const latest = summary.latest
  const currentReviews = reviews.items.filter((r) => r.version_id === summary.current_version_id)
  const olderReviews = reviews.items.filter((r) => r.version_id !== summary.current_version_id)

  return (
    <div className="space-y-3">
      <Card className={cx('p-4', summary.approval_ready ? 'border-moss-400/25 bg-moss-400/5' : 'border-gold-400/25 bg-gold-400/5')}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className={cx('text-[13px]', summary.approval_ready ? 'text-moss-400' : 'text-gold-400')}>
              {summary.approval_ready ? '当前版本审核通过，可以人工批准' : '当前版本还不能批准'}
            </p>
            <p className="mt-1 text-[12px] text-fg-muted">
              审核只对当前脚本版本有效；保存新版本后，以前通过的审核不会自动继承。
            </p>
          </div>
          {canEdit ? (
            <Button
              size="sm"
              variant="outline"
              loading={requestAudit.isPending}
              disabled={!currentVersion}
              onClick={() => requestAudit.mutate()}
            >
              提交 AI 审核
            </Button>
          ) : null}
        </div>
        {summary.approval_blockers.length > 0 ? (
          <ul className="mt-3 space-y-1 text-[12px] text-ember-400">
            {summary.approval_blockers.map((b, i) => (
              <li key={i}>✕ {b}</li>
            ))}
          </ul>
        ) : null}
        {!currentVersion ? <p className="mt-2 text-[12px] text-gold-400">先保存脚本，才能送审。</p> : null}
        {auditError ? <p className="mt-2 text-[12px] text-ember-400">创建审核提案失败：{auditError}</p> : null}
      </Card>

      {latest ? (
        <Card className="p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[13px] text-mist-100">当前版本最新结论</p>
            <div className="flex items-center gap-2 text-[11.5px] text-fg-muted">
              <span className={decisionTone(latest.decision)}>{REVIEW_DECISION_LABELS[latest.decision] ?? latest.decision}</span>
              <span>{latest.reviewer_user_id ? '人工审核' : 'AI 审核（提案）'}</span>
              {latest.score !== null ? <span>平均 {latest.score}/5</span> : null}
              <span>{formatTime(latest.created_at)}</span>
            </div>
          </div>
          {latest.notes ? <p className="mt-2 whitespace-pre-wrap text-[12.5px] text-mist-300">{latest.notes}</p> : null}
          <ReviewFindings findings={latest.findings} />
        </Card>
      ) : (
        <Card className="p-4 text-[12.5px] text-fg-muted">
          当前版本还没有审核结论。可以提交给内容审核智能体，或在下方记录一次人工审核。
        </Card>
      )}

      {proposal ? (
        <ProposalCard
          ws={ws}
          contentId={contentId}
          proposal={proposal}
          approved={planApproved}
          approving={approvingPlan}
          error={planError}
          onApprove={() => onApprovePlan(proposal.id)}
          onDismiss={onDismissProposal}
          locked={false}
        />
      ) : null}

      {canEdit ? (
        <Card className="p-4">
          <p className="text-[13px] text-mist-100">记录人工审核</p>
          <p className="mt-1 text-[12px] text-fg-muted">
            记录结论不会单独改变内容状态。审核通过后，回到页面顶部点「批准」。
          </p>
          <div className="mt-3 grid gap-2 sm:grid-cols-3">
            <select className={inputClass} value={decision} onChange={(e) => setDecision(e.target.value as ReviewDecision)}>
              <option value="approved">通过</option>
              <option value="needs_revision">需修改</option>
              <option value="rejected">拒绝</option>
            </select>
            <select className={inputClass} value={reviewType} onChange={(e) => setReviewType(e.target.value as ReviewType)}>
              <option value="quality">质量</option>
              <option value="factuality">事实</option>
              <option value="brand">品牌</option>
              <option value="safety">安全</option>
              <option value="user">用户反馈</option>
            </select>
            <input
              className={inputClass}
              value={score}
              onChange={(e) => setScore(e.target.value)}
              placeholder="评分 0–5（可选）"
              inputMode="decimal"
            />
          </div>
          <textarea
            className={`${inputClass} mt-2 min-h-20`}
            value={findings}
            onChange={(e) => setFindings(e.target.value)}
            placeholder="发现的问题或通过理由，每行一条（可选）"
          />
          <textarea
            className={`${inputClass} mt-2 min-h-16`}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="审核备注（可选）"
          />
          <div className="mt-2">
            <Button size="sm" loading={record.isPending} disabled={!currentVersion} onClick={() => record.mutate()}>
              记录 {REVIEW_DECISION_LABELS[decision]}
            </Button>
          </div>
          {formError ? <p className="mt-2 text-[12px] text-ember-400">记录失败：{formError}</p> : null}
          {record.isSuccess ? <p className="mt-2 text-[12px] text-moss-400">审核结论已记录在当前版本。</p> : null}
        </Card>
      ) : null}

      <Card className="p-4">
        <p className="text-[13px] text-mist-100">审核历史</p>
        {currentReviews.length > 0 ? (
          <div className="mt-3 space-y-2">
            {currentReviews.map((r) => (
              <ReviewRow key={r.id} review={r} />
            ))}
          </div>
        ) : (
          <p className="mt-2 text-[12.5px] text-fg-muted">当前版本没有审核记录。</p>
        )}
        {olderReviews.length > 0 ? (
          <>
            <p className="mt-4 text-[12px] text-fg-muted">旧版本审核（仅留档，不能放行当前版本）</p>
            <div className="mt-2 space-y-2 opacity-70">
              {olderReviews.map((r) => (
                <ReviewRow key={r.id} review={r} />
              ))}
            </div>
          </>
        ) : null}
      </Card>
    </div>
  )
}

function ReviewRow({ review }: { review: Review }) {
  return (
    <div className="rounded border border-ink-700 p-2.5 text-[12px]">
      <div className="flex flex-wrap items-center gap-2 text-fg-muted">
        <span className={decisionTone(review.decision)}>{REVIEW_DECISION_LABELS[review.decision] ?? review.decision}</span>
        <span>{review.reviewer_user_id ? '人工' : 'AI 提案'}</span>
        {review.score !== null ? <span>{review.score}/5</span> : null}
        <span>{formatTime(review.created_at)}</span>
      </div>
      {review.notes ? <p className="mt-1 whitespace-pre-wrap text-mist-300">{review.notes}</p> : null}
      <ReviewFindings findings={review.findings} />
    </div>
  )
}

function ReviewFindings({ findings }: { findings: Review['findings'] }) {
  if (findings.length === 0) return null
  return (
    <div className="mt-2 space-y-1 text-[12px]">
      {findings.map((f, i) => (
        <div key={i} className="text-fg-muted">
          {f.kind === 'scores' && f.scores ? (
            <span>评分：{Object.entries(f.scores).map(([k, v]) => `${k} ${v}`).join(' · ')}</span>
          ) : f.kind === 'strengths' && f.items ? (
            <span className="text-moss-400">保留：{f.items.join('；')}</span>
          ) : f.text ? (
            <span className={f.kind === 'blocking_issue' ? 'text-ember-400' : f.kind === 'revision_priority' ? 'text-gold-400' : ''}>
              {f.kind === 'blocking_issue' ? '阻断：' : f.kind === 'revision_priority' ? '建议：' : ''}
              {f.text}
            </span>
          ) : null}
        </div>
      ))}
    </div>
  )
}

function decisionTone(decision: string): string {
  if (decision === 'approved') return 'text-moss-400'
  if (decision === 'rejected') return 'text-ember-400'
  return 'text-gold-400'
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

type ProposalState = { kind: 'script' | 'action' | 'variants' | 'audit' | 'platform'; id: string; title: string }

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
  onReviewsSettled,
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
  onReviewsSettled?: () => void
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
  // Invalidate once per settled proposal. The callback may be recreated by the parent,
  // so the ref keeps the effect tied to the plan's terminal status only.
  const settledStatus = approved && node ? node.status : null
  const settledRef = useRef<string | null>(null)
  const settleCallbackRef = useRef(onReviewsSettled)
  useEffect(() => {
    settleCallbackRef.current = onReviewsSettled
  }, [onReviewsSettled])
  useEffect(() => {
    if (!settledStatus || !['succeeded', 'failed', 'skipped', 'cancelled'].includes(settledStatus)) return
    const key = `${proposal.id}:${settledStatus}`
    if (settledRef.current === key) return
    settledRef.current = key
    settleCallbackRef.current?.()
  }, [settledStatus, proposal.id])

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
      {approved && node?.status === 'succeeded' && proposal.kind === 'platform' ? (
        <p className="text-moss-400">平台格式已生成，请在下方「目标平台发布格式」查看；不会自动发布。</p>
      ) : null}
      {approved && node?.status === 'succeeded' && proposal.kind === 'audit' ? (
        <p className="text-moss-400">
          审核结论已记录在当前版本；它不会自动批准内容。请确认结论后在「审核」标签做人工决定。
        </p>
      ) : null}
      {approved && node?.status === 'succeeded' && !isVariants && proposal.kind !== 'audit' && proposal.kind !== 'platform' ? (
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
                [{j + 1}] {beatLabel(section.beat)}（{section.seconds} 秒）口播：{section.voiceover || '（空）'} · 画面：{section.visual || '（空）'}
              </li>
            ))}
          </ol>
          <p className="mt-1.5 text-fg-muted">行动号召：{v.cta || '（空）'} · 备注：{v.notes || '（空）'}</p>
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
  { key: 'rewrite_cta', label: '重写行动号召', hint: '例如：改成私信「量体」预约到店' },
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
  const [selectedAction, setSelectedAction] = useState<Exclude<AiActionKind, 'rewrite_section'> | null>(null)
  const text = instruction.trim() || undefined
  const variantsHint = variantNote.trim() || undefined
  const selected = ACTIONS.find((a) => a.key === selectedAction) ?? null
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
          <Button
            key={a.key}
            size="sm"
            variant={selectedAction === a.key ? 'primary' : 'outline'}
            aria-pressed={selectedAction === a.key}
            disabled={busy}
            onClick={() => setSelectedAction((current) => (current === a.key ? null : (a.key as Exclude<AiActionKind, 'rewrite_section'>)))}
            title={a.hint}
          >
            {a.label}
          </Button>
        ))}
      </div>
      <p className="mt-2 text-[11.5px] text-fg-muted">
        {selected ? `当前动作：${selected.label}。${selected.hint}` : '先选择一个动作，再点下方的「执行所选动作」。'}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          disabled={busy || !selectedAction}
          onClick={() => selectedAction && onAction(selectedAction, text)}
        >
          执行所选动作
        </Button>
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
