import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, ErrorState, Skeleton, StatusPill, formatTime } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import {
  CONTENT_STATUS_LABELS,
  CONTENT_STATUS_TONE,
  EMPTY_CONTENT,
  NEXT_STATUS,
  type ContentDetail,
  type ContentVersion,
  type ScriptDiffItem,
} from '../../lib/content-types'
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
  const [planId, setPlanId] = useState<string | null>(null)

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
    onSuccess: (d) => setPlanId(d.plan.id),
  })

  const approvePlan = useMutation({
    mutationFn: (id: string) => request<unknown>(`/api/v1/workspaces/${ws}/plans/${id}/approve`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['content', ws, contentId] })
      void qc.invalidateQueries({ queryKey: ['content-versions', ws, contentId] })
    },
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

      {planId ? (
        <Card className="mb-4 p-3 text-[12.5px]">
          <p className="text-gold-400">脚本生成计划已创建，批准后才会调用模型。</p>
          <div className="mt-2 flex gap-2">
            <Button size="sm" loading={approvePlan.isPending} onClick={() => approvePlan.mutate(planId)}>
              批准并生成
            </Button>
            {approvePlan.isError ? <span className="text-ember-400">{(approvePlan.error as Error).message}</span> : null}
          </div>
        </Card>
      ) : null}

      {tab === 'script' ? (
        <div className="space-y-3">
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
}: {
  ws: string
  contentId: string
  versions: ContentVersion[]
  currentId: string | null
}) {
  const [selected, setSelected] = useState<string | null>(versions[0]?.id ?? null)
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
              v{v.version} · {v.source === 'ai' ? 'AI' : v.source === 'topic' ? '选题' : '手工'}
            </span>
            {v.id === currentId ? <span className="text-[10.5px] text-moss-400">当前</span> : null}
          </button>
        ))}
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
          <p className="mt-3 text-[11.5px] text-fg-muted">
            当前选中：v{versions.find((v) => v.id === selected)?.version ?? '-'} ·{' '}
            {formatTime(versions.find((v) => v.id === selected)?.created_at ?? null)}
          </p>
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
