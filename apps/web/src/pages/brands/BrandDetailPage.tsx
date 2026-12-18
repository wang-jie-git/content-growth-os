import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Button, Card, ErrorState, Skeleton, formatTime } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import {
  EMPTY_DNA,
  type BrandDetail,
  type BrandProfile,
  type Completeness,
  type DiffItem,
  type Dna,
} from '../../lib/brand-types'
import { DnaEditor } from './DnaEditor'
import { InterviewPanel } from './InterviewPanel'
import { ProfileBadge } from './ProfileBadge'
import { ContextList } from './ContextList'
import { BrandFactsPanel } from './BrandFactsPanel'
import { RawJson } from '../ai-team/OutputSummary'

const TABS = [
  { key: 'facts', label: '品牌事实' },
  { key: 'profiles', label: '品牌基因版本' },
  { key: 'interview', label: '品牌访谈' },
  { key: 'context', label: 'AI 上下文' },
] as const

export function useBrand(ws: string, brandId: string | undefined) {
  return useQuery({
    queryKey: ['brand', ws, brandId],
    queryFn: () => request<BrandDetail>(`/api/v1/workspaces/${ws}/brands/${brandId}`),
    enabled: Boolean(brandId),
  })
}

export function BrandDetailPage() {
  const { brandId } = useParams<{ brandId: string }>()
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const [tab, setTab] = useState<(typeof TABS)[number]['key']>('profiles')
  const detail = useBrand(ws, brandId)
  const profiles = useQuery({
    queryKey: ['profiles', ws, brandId],
    queryFn: () => request<Page<BrandProfile>>(`/api/v1/workspaces/${ws}/brands/${brandId}/profiles`),
    enabled: Boolean(brandId),
  })

  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [draft, setDraft] = useState<Dna>(EMPTY_DNA)
  const [dirty, setDirty] = useState(false)
  const [generateNote, setGenerateNote] = useState('')
  const [generateError, setGenerateError] = useState<string | null>(null)

  const list = profiles.data?.items ?? []
  const selected = useMemo(() => list.find((p) => p.id === selectedId) ?? list[0] ?? null, [list, selectedId])

  useEffect(() => {
    if (selected && !dirty) setDraft(selected.profile_json.dna)
  }, [selected?.id])

  const generate = useMutation({
    mutationFn: () =>
      request<{ task_id: string }>(`/api/v1/workspaces/${ws}/brands/${brandId}/generate-dna`, {
        method: 'POST',
        body: { instruction: generateNote || null },
      }),
    onSuccess: (res) => {
      setGenerateNote('')
      // A single setTimeout was wrong: a model call that runs longer than 3s left the
      // page showing "no DNA" forever, with no error and no way to tell it was working.
      void pollTask(res.task_id)
    },
  })

  async function pollTask(taskId: string) {
    const deadline = Date.now() + 120_000
    while (Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, 1500))
      try {
        const t = await request<{ status: string; error_message?: string | null }>(
          `/api/v1/workspaces/${ws}/ai-tasks/${taskId}`,
        )
        if (t.status === 'succeeded') {
          // refetch (not invalidate): invalidate only marks data stale and the UI can
          // still paint the old "0 versions" until a later render triggers a fetch.
          await Promise.all([
            qc.refetchQueries({ queryKey: ['profiles', ws, brandId] }),
            qc.refetchQueries({ queryKey: ['brand', ws, brandId] }),
          ])
          return
        }
        if (t.status === 'failed' || t.status === 'cancelled') {
          setGenerateError(t.error_message || '生成失败，请重试')
          return
        }
      } catch {
        // keep polling: a transient network error must not end the wait
      }
    }
    setGenerateError('生成超时（2 分钟），请到 AI 内容团队查看任务状态')
  }

  const save = useMutation({
    mutationFn: async () => {
      if (!selected) throw new Error('没有可编辑的版本')
      if (selected.status !== 'draft') {
        return request<BrandProfile>(`/api/v1/workspaces/${ws}/brands/${brandId}/profiles`, {
          method: 'POST',
          body: { profile_json: { dna: draft, meta: {} } },
        })
      }
      return request<BrandProfile>(`/api/v1/workspaces/${ws}/brands/${brandId}/profiles/${selected.id}`, {
        method: 'PATCH',
        body: { profile_json: { dna: draft, meta: selected.profile_json.meta } },
      })
    },
    onSuccess: (p) => {
      setDirty(false)
      setSelectedId(p.id)
      void qc.invalidateQueries({ queryKey: ['profiles', ws, brandId] })
      void qc.invalidateQueries({ queryKey: ['brand', ws, brandId] })
    },
  })

  const approve = useMutation({
    mutationFn: (payload: { profileId: string; reason?: string }) =>
      request<BrandProfile>(`/api/v1/workspaces/${ws}/brands/${brandId}/profiles/${payload.profileId}/approve`, {
        method: 'POST',
        body: { override_reason: payload.reason ?? null },
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['profiles', ws, brandId] })
      void qc.invalidateQueries({ queryKey: ['brand', ws, brandId] })
      void qc.invalidateQueries({ queryKey: ['brands', ws] })
    },
  })

  const restore = useMutation({
    mutationFn: (profileId: string) =>
      request<BrandProfile>(`/api/v1/workspaces/${ws}/brands/${brandId}/profiles/${profileId}/restore`, { method: 'POST' }),
    onSuccess: (p) => {
      setSelectedId(p.id)
      void qc.invalidateQueries({ queryKey: ['profiles', ws, brandId] })
      void qc.invalidateQueries({ queryKey: ['brand', ws, brandId] })
    },
  })

  if (detail.isLoading) return <div className="mx-auto max-w-6xl px-8 py-10"><Skeleton className="h-72" /></div>
  if (detail.isError) return <div className="mx-auto max-w-6xl px-8 py-10"><ErrorState error={detail.error} onRetry={() => void detail.refetch()} /></div>

  const d = detail.data!
  const comp: Completeness | null = selected?.completeness ?? d.completeness

  return (
    <div className="mx-auto max-w-6xl px-8 py-10">
      <Link to="/brands" className="text-[12.5px] text-fg-muted hover:text-mist-300">
        ← 品牌中心
      </Link>
      <header className="mt-3 mb-6 flex items-end justify-between gap-6">
        <div>
          <h1 className="font-display text-[28px] text-mist-100">{d.brand.name}</h1>
          <p className="mt-1 text-[13px] text-mist-300">
            {d.brand.industry ?? '未填行业'}
            {d.brand.website ? ` · ${d.brand.website}` : ''} · 访谈 {d.interview_progress.answered}/{d.interview_progress.total}
          </p>
        </div>
        <div className="text-right">
          {d.current_profile ? (
            <p className="text-[12.5px] text-moss-400">正式版本 v{d.current_profile.version} · {formatTime(d.current_profile.approved_at)} 批准</p>
          ) : (
            <p className="text-[12.5px] text-gold-400">尚无已批准的品牌基因</p>
          )}
          <p className="mt-1 text-[11.5px] text-fg-muted">共 {d.profiles_count} 个版本</p>
        </div>
      </header>

      {comp ? <CompletenessBar comp={comp} /> : null}

      <div className="mt-6 mb-4 flex gap-1 rounded-md border border-ink-700 p-0.5 text-[13px]">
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

      {tab === 'facts' ? (
        <BrandFactsPanel brand={d.brand} />
      ) : tab === 'interview' ? (
        <InterviewPanel ws={ws} brandId={brandId!} onDone={() => {
          void qc.invalidateQueries({ queryKey: ['brand', ws, brandId] })
        }} />
      ) : tab === 'context' ? (
        <ContextPreview ws={ws} brandId={brandId!} />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
          <aside className="space-y-3">
            <Card className="p-4">
              <p className="text-[12px] text-fg-muted">AI 起草</p>
              <p className="mt-1 text-[12.5px] leading-relaxed text-mist-300">
                读取品牌资料、访谈回答与当前正式版本，生成新的草稿版本。不会覆盖任何已有内容。
              </p>
              <textarea
                className="mt-3 w-full rounded border border-ink-600 bg-ink-950/60 px-2 py-1.5 text-[12.5px] text-mist-100 outline-none placeholder:text-fg-muted"
                rows={2}
                placeholder="补充要求（可选）：例如「定位别写得太文青」"
                value={generateNote}
                onChange={(e) => setGenerateNote(e.target.value)}
              />
              <Button
                className="mt-3 w-full"
                size="sm"
                onClick={() => {
                  setGenerateError(null)
                  generate.mutate()
                }}
                loading={generate.isPending}
              >
                生成 品牌基因草稿
              </Button>
              {generateError ? (
                <p className="mt-2 rounded border border-ember-500/30 bg-ember-500/5 p-2 text-[11.5px] text-ember-400">
                  {generateError}
                </p>
              ) : null}
              {generate.data ? (
                <Link to={`/ai-team/tasks/${generate.data.task_id}`} className="mt-2 block text-[11.5px] text-moss-400 hover:underline">
                  查看本次任务追踪 →
                </Link>
              ) : null}
              {generate.isError ? <p className="mt-2 text-[11.5px] text-ember-400">{(generate.error as Error).message}</p> : null}
            </Card>

            <Card className="divide-y divide-ink-800">
              {list.length === 0 ? (
                <p className="p-4 text-[12.5px] text-fg-muted">还没有任何版本。</p>
              ) : (
                list.map((p) => (
                  <button
                    key={p.id}
                    onClick={() => {
                      if (dirty && !confirm('当前编辑尚未保存，切换版本会丢失这些修改。继续？')) return
                      setDirty(false)
                      setSelectedId(p.id)
                    }}
                    className={cx(
                      'flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left text-[12.5px]',
                      selected?.id === p.id ? 'bg-ink-800/80 text-mist-100' : 'text-mist-300 hover:bg-ink-800/40',
                    )}
                  >
                    <span>
                      v{p.version} · {p.source === 'ai' ? 'AI' : p.source === 'restored' ? '恢复' : '手工'}
                    </span>
                    <ProfileBadge status={p.status} />
                  </button>
                ))
              )}
            </Card>
          </aside>

          {selected ? (
            <div className="space-y-4">
              <VersionHeader
                profile={selected}
                dirty={dirty}
                onSave={() => save.mutate()}
                saving={save.isPending}
                saveError={save.error}
                onApprove={(reason) => approve.mutate({ profileId: selected.id, reason })}
                approving={approve.isPending}
                approveError={approve.error}
                onRestore={() => restore.mutate(selected.id)}
                restoring={restore.isPending}
                hasCanonical={Boolean(d.current_profile)}
              />
              <DnaEditor
                dna={draft}
                readOnly={selected.status !== 'draft'}
                onChange={(next) => {
                  setDraft(next)
                  setDirty(true)
                }}
              />
              {selected.task_id ? (
                <Link to={`/ai-team/tasks/${selected.task_id}`} className="text-[12px] text-fg-muted hover:text-mist-300">
                  本版本由 AI 任务生成 → 查看追踪
                </Link>
              ) : null}
              {selected.summary ? (
                <Card className="p-4">
                  <p className="text-[11.5px] text-fg-muted">AI 摘要</p>
                  <p className="mt-1 text-[13px] leading-relaxed text-mist-200">{selected.summary}</p>
                </Card>
              ) : null}
            </div>
          ) : (
            <Card className="p-8 text-center">
              <p className="font-display text-[17px] text-mist-100">还没有品牌基因</p>
              <p className="mt-2 text-[13px] text-mist-300">
                {generate.isPending || generate.data
                  ? '正在生成…完成后这里会自动刷新。'
                  : '先完成品牌访谈，再点左侧「生成 品牌基因草稿」。'}
              </p>
            </Card>
          )}
        </div>
      )}
    </div>
  )
}

function CompletenessBar({ comp }: { comp: Completeness }) {
  const [open, setOpen] = useState(false)
  return (
    <Card className="p-4">
      <div className="flex items-center justify-between text-[12.5px]">
        <span className="text-mist-200">
          完整度 {comp.filled}/{comp.total}
          {comp.ready ? <span className="ml-2 text-moss-400">核心段落齐备</span> : <span className="ml-2 text-gold-400">缺：{comp.essential_missing.join('、')}</span>}
        </span>
        <button className="text-[11.5px] text-fg-muted hover:text-mist-300" onClick={() => setOpen((v) => !v)}>
          {open ? '收起' : '查看逐项'}
        </button>
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-ink-700">
        <div className="h-full rounded-full bg-ember-500" style={{ width: `${comp.score * 100}%` }} />
      </div>
      {open ? (
        <div className="mt-3 grid grid-cols-2 gap-1.5 text-[12px] md:grid-cols-4">
          {comp.sections.map((s) => (
            <span key={s.key} className={s.filled ? 'text-moss-400' : s.essential ? 'text-gold-400' : 'text-fg-muted'} title={s.hint}>
              {s.filled ? '●' : '○'} {s.label}
            </span>
          ))}
        </div>
      ) : null}
    </Card>
  )
}

function VersionHeader({
  profile,
  dirty,
  onSave,
  saving,
  saveError,
  onApprove,
  approving,
  approveError,
  onRestore,
  restoring,
  hasCanonical,
}: {
  profile: BrandProfile
  dirty: boolean
  onSave: () => void
  saving: boolean
  saveError: unknown
  onApprove: (reason?: string) => void
  approving: boolean
  approveError: unknown
  onRestore: () => void
  restoring: boolean
  hasCanonical: boolean
}) {
  const [showApprove, setShowApprove] = useState(false)
  const [reason, setReason] = useState('')
  const isDraft = profile.status === 'draft'
  const ready = profile.completeness.ready

  const firstApprove = () => {
    if (ready) {
      if (confirm(`批准 v${profile.version} 为正式版本？此前已批准的版本会被标记为「已被取代」，但不会被删除。`)) onApprove()
      return
    }
    setShowApprove(true)
  }

  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-[13px]">
          <span className="font-display text-[16px] text-mist-100">v{profile.version}</span>
          <ProfileBadge status={profile.status} />
          <span className="text-[11.5px] text-fg-muted">
            {profile.status === 'approved' ? '已批准（正式）' : profile.status === 'superseded' ? '已被更新版本取代' : '草稿'} · {formatTime(profile.created_at)}
          </span>
          {dirty ? <span className="text-[11.5px] text-gold-400">未保存</span> : null}
        </div>
        <div className="flex items-center gap-2">
          {isDraft ? (
            <Button size="sm" variant="outline" onClick={onSave} loading={saving} disabled={!dirty}>
              {dirty ? '保存草稿' : '已保存'}
            </Button>
          ) : null}
          {profile.status !== 'approved' ? (
            <Button size="sm" variant="outline" onClick={onRestore} loading={restoring}>
              恢复为新版本
            </Button>
          ) : null}
          {isDraft ? (
            <Button size="sm" onClick={firstApprove} loading={approving}>
              批准为正式版本
            </Button>
          ) : null}
        </div>
      </div>

      {isDraft && !ready ? (
        <div className="mt-3 rounded-lg border border-gold-400/25 bg-gold-400/5 p-3 text-[12.5px] text-gold-400">
          核心段落缺失：{profile.completeness.essential_missing.join('、')}。可以先补齐，或填写理由后强制批准。
        </div>
      ) : null}

      {showApprove ? (
        <div className="mt-3 space-y-2 rounded-lg border border-ink-700 bg-ink-950/40 p-3">
          <p className="text-[12.5px] text-mist-200">强制批准需要填写理由（会写入审计记录）。</p>
          <textarea
            className="w-full rounded border border-ink-600 bg-ink-950/60 px-2 py-1.5 text-[12.5px] text-mist-100"
            rows={2}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="例如：试点期先上线，本周补齐受众画像"
          />
          <div className="flex gap-2">
            <Button size="sm" disabled={!reason.trim()} loading={approving} onClick={() => onApprove(reason)}>
              确认强制批准
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setShowApprove(false)}>
              取消
            </Button>
          </div>
        </div>
      ) : null}

      {saveError ? <p className="mt-2 text-[12px] text-ember-400">{(saveError as Error).message}</p> : null}
      {approveError ? (
        <p className="mt-2 text-[12px] text-ember-400">
          批准失败：{(approveError as Error).message}
        </p>
      ) : null}
      {!hasCanonical && profile.status === 'approved' ? <p className="mt-2 text-[12px] text-moss-400">已是该品牌的正式版本。</p> : null}
    </Card>
  )
}

function ContextPreview({ ws, brandId }: { ws: string; brandId: string }) {
  const q = useQuery({
    queryKey: ['context', ws, brandId],
    queryFn: () => request<{ context: Record<string, unknown> }>(`/api/v1/workspaces/${ws}/brands/${brandId}/context-preview`),
  })
  const diff = useQuery({
    queryKey: ['diff', ws, brandId],
    queryFn: async () => {
      const profiles = await request<Page<BrandProfile>>(`/api/v1/workspaces/${ws}/brands/${brandId}/profiles`)
      const latest = profiles.items.find((p) => p.status === 'draft') ?? profiles.items[0]
      if (!latest) return { items: [] as DiffItem[] }
      return request<Page<DiffItem>>(`/api/v1/workspaces/${ws}/brands/${brandId}/profiles/${latest.id}/diff`)
    },
  })

  if (q.isLoading) return <Skeleton className="h-64" />
  if (q.isError) return <ErrorState error={q.error} />

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="p-4">
        <h3 className="font-display text-[16px] text-mist-100">AI 生成时会看到的品牌信息</h3>
        <p className="mt-1 text-[11.5px] text-fg-muted">
          生成任务时真实塞进 prompt 的内容，没有隐藏字段。空的部分就是 AI 也不知道的部分。
        </p>
        <ContextList context={q.data?.context} />
        <RawJson value={q.data?.context} />
      </Card>
      <Card className="p-4">
        <h3 className="font-display text-[16px] text-mist-100">最新草稿 vs 正式版本</h3>
        <p className="mt-1 text-[11.5px] text-fg-muted">批准前先看差异，避免把不该改的地方批准上去。</p>
        <div className="mt-3 space-y-2">
          {(diff.data?.items.length ?? 0) === 0 ? (
            <p className="text-[12.5px] text-fg-muted">无差异或尚无草稿。</p>
          ) : (
            diff.data?.items.map((item) => (
              <div key={item.key} className="rounded border border-ink-700 p-2.5 text-[12px]">
                <p className="text-mist-200">{item.label}</p>
                <p className="mt-1 text-fg-muted line-through">{renderValue(item.before)}</p>
                <p className="text-moss-400">{renderValue(item.after)}</p>
              </div>
            ))
          )}
        </div>
      </Card>
    </div>
  )
}

function renderValue(v: unknown): string {
  if (v === null || v === undefined) return '（空）'
  if (typeof v === 'string') return v || '（空）'
  if (Array.isArray(v)) return v.length ? v.join(' / ') : '（空）'
  if (typeof v === 'object') {
    const entries = Object.entries(v as Record<string, string>)
    return entries.length ? entries.map(([k, val]) => `${k}: ${val}`).join(' / ') : '（空）'
  }
  return String(v)
}

