import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Button, Card, Skeleton, StatusPill } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import {
  EMPTY_PLAN,
  PLAN_STATUS_LABELS,
  type ChecklistItem,
  type PlanDetail,
  type PlanJson,
  type Shot,
} from '../../lib/production-types'

export function ProductionPanel({ contentId, canGenerate, contentType = 'short_video' }: { contentId: string; canGenerate: boolean; contentType?: string }) {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const [draft, setDraft] = useState<PlanJson>(EMPTY_PLAN)
  const [dirty, setDirty] = useState(false)
  const [planId, setPlanId] = useState<string | null>(null)

  const detail = useQuery({
    queryKey: ['production-plan', ws, contentId],
    queryFn: () => request<PlanDetail>(`/api/v1/workspaces/${ws}/contents/${contentId}/production-plan`),
    retry: false,
  })

  useEffect(() => {
    if (detail.data && !dirty) setDraft(detail.data.plan.plan_json)
  }, [detail.data, dirty])

  const save = useMutation({
    mutationFn: () =>
      request<PlanDetail>(`/api/v1/workspaces/${ws}/contents/${contentId}/production-plan`, {
        method: 'PUT',
        body: draft,
      }),
    onSuccess: () => {
      setDirty(false)
      void qc.invalidateQueries({ queryKey: ['production-plan', ws, contentId] })
    },
  })

  const setStatus = useMutation({
    mutationFn: (status: string) =>
      request<PlanDetail>(`/api/v1/workspaces/${ws}/contents/${contentId}/production-plan/status`, {
        method: 'POST',
        body: { status },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['production-plan', ws, contentId] }),
  })

  const toggle = useMutation({
    mutationFn: (p: { id: string; is_done: boolean }) =>
      request<ChecklistItem>(`/api/v1/workspaces/${ws}/production-checklist/${p.id}/toggle`, {
        method: 'POST',
        body: { is_done: p.is_done },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['production-plan', ws, contentId] }),
  })

  const generate = useMutation({
    mutationFn: () =>
      request<{ plan: { id: string } }>(`/api/v1/workspaces/${ws}/contents/${contentId}/generate-production-plan`, {
        method: 'POST',
      }),
    onSuccess: (d) => setPlanId(d.plan.id),
  })

  const approvePlan = useMutation({
    mutationFn: (id: string) => request<unknown>(`/api/v1/workspaces/${ws}/plans/${id}/approve`, { method: 'POST' }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['production-plan', ws, contentId] }),
  })

  const patch = (p: Partial<PlanJson>) => {
    setDraft({ ...draft, ...p })
    setDirty(true)
  }
  const patchShot = (i: number, p: Partial<Shot>) =>
    patch({ shot_list: draft.shot_list.map((s, j) => (j === i ? { ...s, ...p } : s)) })

  const hasPlan = detail.isSuccess
  const d = detail.data
  const isTimedVideo = contentType === 'short_video' || contentType === 'live_outline'
  const planNoun = isTimedVideo ? '拍摄方案' : '制作方案'
  const generationNoun = isTimedVideo ? '拍摄方案' : '制作方案'
  const structureNoun = isTimedVideo ? '镜头清单' : '页面 / 段落结构'
  const resourceTitle = isTimedVideo ? '场地与道具' : '素材来源与制作材料'
  const resourceOneLabel = isTimedVideo ? '场地' : '素材来源'
  const resourceTwoLabel = isTimedVideo ? '道具' : '制作材料'
  const resourceThreeLabel = isTimedVideo ? '拍摄方式' : '制作方式'
  const checklistNoun = isTimedVideo ? '拍摄清单' : '制作清单'
  const notesOneLabel = isTimedVideo ? '剪辑说明' : '排版 / 校对说明'
  const notesTwoLabel = isTimedVideo ? '字幕说明' : '可读性说明'
  const notesFourLabel = isTimedVideo ? '补拍空镜' : '备用素材 / 延展页'

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-[12.5px] text-fg-muted">
          {d ? (
            <>
              <StatusPill status={d.plan.status === 'completed' ? 'succeeded' : 'queued'} label={PLAN_STATUS_LABELS[d.plan.status] ?? d.plan.status} />
              <span>方案 v{d.plan.version}</span>
            </>
          ) : (
            <span>还没有{planNoun}</span>
          )}
        </div>
        <div className="flex gap-2">
          {canGenerate ? (
            <Button size="sm" variant="outline" onClick={() => generate.mutate()} loading={generate.isPending}>
              AI 生成{generationNoun}
            </Button>
          ) : null}
          {hasPlan ? (
            <Button size="sm" onClick={() => save.mutate()} loading={save.isPending} disabled={!dirty}>
              {dirty ? '保存（新版本）' : '已保存'}
            </Button>
          ) : null}
        </div>
      </div>

      {planId ? (
        <Card className="p-3 text-[12.5px]">
          <p className="text-gold-400">{planNoun}生成计划已创建，批准后才会调用模型。</p>
          <div className="mt-2 flex items-center gap-2">
            <Button size="sm" loading={approvePlan.isPending} onClick={() => approvePlan.mutate(planId)}>
              批准并生成
            </Button>
            {approvePlan.isError ? <span className="text-ember-400">{(approvePlan.error as Error).message}</span> : null}
          </div>
        </Card>
      ) : null}

      {detail.isLoading ? <Skeleton className="h-40" /> : null}

      {detail.isError ? (
        <Card className="p-4 text-[12.5px] text-fg-muted">
          还没有{planNoun}。先有脚本并标记为「待生产」，再生成{planNoun}。
        </Card>
      ) : null}

      {d ? (
        <>
          <Card className={cx('p-3 text-[12.5px]', d.readiness.ready ? 'border-moss-400/25 bg-moss-400/5' : 'border-gold-400/25 bg-gold-400/5')}>
            <div className="flex flex-wrap items-center gap-3">
              <span className={d.readiness.ready ? 'text-moss-400' : 'text-gold-400'}>
                {d.readiness.ready ? (isTimedVideo ? '方案可以开拍' : '方案可以制作') : (isTimedVideo ? '还不能开拍' : '还不能制作')}
              </span>
              <span className="text-fg-muted">
                {d.readiness.shot_count} 个{isTimedVideo ? '镜头' : '执行单元'}{isTimedVideo ? ` · 合计 ${d.readiness.total_duration}s` : ''}
                {d.script_duration ? ` / 脚本 ${d.script_duration}s` : ''}
              </span>
              <div className="ml-auto flex gap-1">
                {['ready', 'in_progress', 'completed'].map((s) => (
                  <button
                    key={s}
                    onClick={() => setStatus.mutate(s)}
                    className="rounded border border-ink-600 px-2 py-0.5 text-[11.5px] text-fg-muted hover:text-mist-200"
                  >
                    {!isTimedVideo && s === 'ready'
                      ? '待制作'
                      : !isTimedVideo && s === 'in_progress'
                        ? '制作中'
                        : PLAN_STATUS_LABELS[s]}
                  </button>
                ))}
              </div>
            </div>
            {d.readiness.blockers.map((b, i) => (
              <p key={i} className="mt-1 text-ember-400">✕ {b}</p>
            ))}
            {d.readiness.warnings.map((w, i) => (
              <p key={i} className="mt-1 text-gold-400">⚠ {w}</p>
            ))}
            {d.conflicts.map((c, i) => (
              <p key={i} className="mt-1 text-ember-400">✕ {c}</p>
            ))}
            {setStatus.isError ? <p className="mt-1 text-ember-400">{(setStatus.error as Error).message}</p> : null}
          </Card>

          <Card className="p-4">
            <p className="mb-2 text-[13px] text-mist-100">{structureNoun}</p>
            <div className="space-y-2">
              {draft.shot_list.map((s, i) => (
                <div key={i} className="rounded-lg border border-ink-700 p-3">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[11px] text-fg-muted">{String(i + 1).padStart(2, '0')}</span>
                    <input
                      className="flex-1 bg-transparent text-[13px] text-mist-100 outline-none"
                      value={s.shot}
                      onChange={(e) => patchShot(i, { shot: e.target.value })}
                    />
                    {isTimedVideo ? (
                      <>
                        <input
                          type="number"
                          className="w-16 rounded border border-ink-700 bg-transparent px-1 text-right text-[12px] text-mist-200 outline-none"
                          value={s.duration}
                          onChange={(e) => patchShot(i, { duration: Number(e.target.value) })}
                        />
                        <span className="text-[11.5px] text-fg-muted">秒</span>
                      </>
                    ) : (
                      <span className="shrink-0 text-[11px] text-fg-muted">第 {i + 1} 页 / 段</span>
                    )}
                  </div>
                  <p className="mt-1 text-[12px] text-mist-300">
                    <span className="text-fg-muted">{isTimedVideo ? '景别：' : '版式：'}</span>
                    {s.framing || '（未填）'}
                  </p>
                  <p className="text-[12px] text-mist-300">
                    <span className="text-fg-muted">{isTimedVideo ? '画面：' : '视觉 / 排版：'}</span>
                    {s.visual || '（未填）'}
                  </p>
                  <p className="text-[12px] text-mist-300">
                    <span className="text-fg-muted">{isTimedVideo ? '口播：' : '正文：'}</span>
                    {s.dialogue || '（无）'}
                  </p>
                  {s.b_roll ? (
                    <p className="text-[12px] text-fg-muted">
                      <span>{isTimedVideo ? '空镜：' : '备用：'}</span>
                      {s.b_roll}
                    </p>
                  ) : null}
                </div>
              ))}
            </div>
          </Card>

          <div className="grid gap-3 md:grid-cols-2">
            <Card className="p-4 text-[12.5px]">
              <p className="text-[13px] text-mist-100">{resourceTitle}</p>
              <p className="mt-2 text-fg-muted">{resourceOneLabel}</p>
              <ul className="text-mist-300">
                {draft.locations.map((x, i) => (
                  <li key={i}>· {x}</li>
                ))}
              </ul>
              <p className="mt-2 text-fg-muted">{resourceTwoLabel}</p>
              <ul className="text-mist-300">
                {draft.props.map((x, i) => (
                  <li key={i}>· {x}</li>
                ))}
              </ul>
              <p className="mt-2 text-fg-muted">{resourceThreeLabel}</p>
              <p className="text-mist-300">{draft.shoot_mode || '（未填）'}</p>
            </Card>

            <Card className="p-4">
              <p className="text-[13px] text-mist-100">
                {checklistNoun} <span className="text-fg-muted">（{d.checklist.filter((i) => i.is_done).length}/{d.checklist.length}）</span>
              </p>
              <div className="mt-2 space-y-1">
                {d.checklist.map((item) => (
                  <label key={item.id} className="flex items-start gap-2 text-[12.5px]">
                    <input
                      type="checkbox"
                      checked={item.is_done}
                      onChange={(e) => toggle.mutate({ id: item.id, is_done: e.target.checked })}
                      className="mt-0.5 accent-ember-500"
                    />
                    <span className={item.is_done ? 'text-fg-muted line-through' : 'text-mist-300'}>
                      {item.label}
                      {item.details ? <span className="text-fg-faint"> · {item.details}</span> : null}
                    </span>
                  </label>
                ))}
              </div>
            </Card>
          </div>

          <Card className="p-4 text-[12.5px]">
            <div className="grid gap-3 md:grid-cols-2">
              <div>
                <p className="text-fg-muted">{notesOneLabel}</p>
                <p className="text-mist-300">{draft.edit_notes || '（未填）'}</p>
              </div>
              <div>
                <p className="text-fg-muted">{notesTwoLabel}</p>
                <p className="text-mist-300">{draft.subtitle_notes || '（未填）'}</p>
              </div>
              <div>
                <p className="text-fg-muted">封面想法</p>
                <p className="text-mist-300">{draft.cover_idea || '（未填）'}</p>
              </div>
              <div>
                <p className="text-fg-muted">{notesFourLabel}</p>
                <p className="text-mist-300">{draft.b_roll.join(' / ') || '（无）'}</p>
              </div>
            </div>
          </Card>
        </>
      ) : null}
    </div>
  )
}
