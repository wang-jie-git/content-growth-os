import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Button, Card, Skeleton } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { ApiError, request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import { DOMESTIC_PLATFORMS, FOREIGN_PLATFORMS, PLATFORM_LABELS, platformLabel } from '../../lib/labels'
import {
  REQUEST_STATUS_LABELS,
  REQUEST_STATUS_TONE,
  type ExecuteResult,
  type PublishRequest,
  type Readiness,
} from '../../lib/publishing-types'

const OPEN: PublishRequest['status'][] = ['proposed', 'approved']

export function PublishPanel({
  contentId,
  platform: contentPlatform,
  onPlatformCopyPlan,
}: {
  contentId: string
  platform?: string
  onPlatformCopyPlan: (planId: string) => void
}) {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const [url, setUrl] = useState('')
  const [account, setAccount] = useState('')
  const [notes, setNotes] = useState('')
  const [preview, setPreview] = useState<ExecuteResult | null>(null)
  const [blocked, setBlocked] = useState<string | null>(null)
  const [planError, setPlanError] = useState<string | null>(null)
  const [platformError, setPlatformError] = useState<string | null>(null)
  const [targetPlatform, setTargetPlatform] = useState(contentPlatform ?? '')

  const readiness = useQuery({
    queryKey: ['readiness', ws, contentId],
    queryFn: () => request<Readiness>(`/api/v1/workspaces/${ws}/contents/${contentId}/readiness`),
  })

  const requests = useQuery({
    queryKey: ['publish-requests', ws, contentId],
    queryFn: () =>
      request<Page<PublishRequest>>(`/api/v1/workspaces/${ws}/publish-requests?content_id=${contentId}`),
  })

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ['content', ws, contentId] })
    void qc.invalidateQueries({ queryKey: ['publish-requests', ws, contentId] })
    void qc.invalidateQueries({ queryKey: ['readiness', ws, contentId] })
  }

  const changePlatform = useMutation({
    mutationFn: (next: string) =>
      request<{ platform: string }>(`/api/v1/workspaces/${ws}/contents/${contentId}`, {
        method: 'PATCH',
        body: { platform: next },
      }),
    onSuccess: (data) => {
      setTargetPlatform(data.platform)
      setPlatformError(null)
      invalidate()
    },
    onError: (e) => setPlatformError((e as Error).message),
  })

  const generateCopy = useMutation({
    mutationFn: (platform: string) =>
      request<{ plan: { id: string } }>(
        `/api/v1/workspaces/${ws}/contents/${contentId}/generate-platform-copy`,
        { method: 'POST', body: { platform } },
      ),
    onSuccess: (d) => {
      setPlanError(null)
      onPlatformCopyPlan(d.plan.id)
    },
    onError: (e) => {
      const message = e instanceof ApiError && (e.status === 401 || /Bearer|令牌/i.test(e.message))
        ? '登录已失效，请重新登录后重试。'
        : (e as Error).message
      setPlanError(message)
    },
  })

  const latest = requests.data?.items[0] ?? null
  const open = latest && OPEN.includes(latest.status) ? latest : null

  const propose = useMutation({
    mutationFn: () =>
      request<PublishRequest>(`/api/v1/workspaces/${ws}/contents/${contentId}/publish-requests`, {
        method: 'POST',
        body: {},
      }),
    onSuccess: invalidate,
  })

  const act = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'approve' | 'cancel' }) =>
      request<PublishRequest>(`/api/v1/workspaces/${ws}/publish-requests/${id}/${action}`, {
        method: 'POST',
        body: {},
      }),
    onSuccess: invalidate,
  })

  const run = useMutation({
    mutationFn: ({ id, live }: { id: string; live: boolean }) =>
      request<ExecuteResult>(`/api/v1/workspaces/${ws}/publish-requests/${id}/execute`, {
        method: 'POST',
        body: { live },
      }),
    onSuccess: (data) => {
      setPreview(data)
      setBlocked(null)
      invalidate()
    },
    onError: (err) => {
      // A blocked send is not a failure to hide: it is the answer. Show the reason.
      const code = err instanceof ApiError ? String(err.details.error_code ?? err.code) : 'unknown'
      setPreview(null)
      setBlocked(code === 'no_connector' ? 'no_connector' : (err as Error).message)
      invalidate()
    },
  })

  const record = useMutation({
    mutationFn: () =>
      request<unknown>(`/api/v1/workspaces/${ws}/contents/${contentId}/publish-records`, {
        method: 'POST',
        body: {
          platform: platform,
          published_at: new Date().toISOString(),
          post_url: url || null,
          account_name: account || null,
          notes: notes || null,
        },
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['content', ws, contentId] })
      void qc.invalidateQueries({ queryKey: ['readiness', ws, contentId] })
    },
  })

  const records = useQuery({
    queryKey: ['publish-records', ws, contentId],
    queryFn: () =>
      request<Page<{ id: string; platform: string; published_at: string; post_url: string | null }>>(
        `/api/v1/workspaces/${ws}/publish-records?content_id=${contentId}`,
      ),
  })

  const platform = readiness.data?.platform ?? targetPlatform ?? contentPlatform ?? ''
  const busy = propose.isPending || act.isPending || run.isPending || generateCopy.isPending || changePlatform.isPending
  const copy = readiness.data?.platform_copy ?? null

  return (
    <div className="space-y-3">
      <Card className="p-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-[13px] text-mist-100">发布申请</p>
            <p className="mt-1 text-[12px] text-fg-muted">
              自动发布必须先过审批。审批通过后也只有这一处能发出去。
            </p>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-mist-300">
              <span>当前内容平台：<span className="text-mist-100">{platformLabel(platform)}</span></span>
              <span>
                发布连接器：
                <span className={readiness.data?.connector_configured ? 'text-moss-400' : 'text-gold-400'}>
                  {readiness.data?.connector_configured
                    ? `已配置（${readiness.data.connector_id}）`
                    : '未配置；只能演练或人工登记'}
                </span>
              </span>
            </div>
          </div>
          {latest ? (
            <span className={cx('shrink-0 text-[12px]', REQUEST_STATUS_TONE[latest.status])}>
              {REQUEST_STATUS_LABELS[latest.status]}
            </span>
          ) : null}
        </div>

        <div className="mt-3 flex flex-wrap items-end gap-2">
          <label className="min-w-[210px] flex-1">
            <span className="block text-[11.5px] text-fg-muted">目标平台（切换会更新本内容平台）</span>
            <select
              aria-label="目标平台"
              className={input}
              value={targetPlatform}
              onChange={(e) => {
                const next = e.target.value
                setTargetPlatform(next)
                changePlatform.mutate(next)
              }}
              disabled={busy || changePlatform.isPending}
            >
              <optgroup label="国内平台">
                {DOMESTIC_PLATFORMS.map((key) => <option key={key} value={key}>{PLATFORM_LABELS[key]}</option>)}
              </optgroup>
              <optgroup label="外贸平台">
                {FOREIGN_PLATFORMS.map((key) => <option key={key} value={key}>{PLATFORM_LABELS[key]}</option>)}
              </optgroup>
            </select>
          </label>
          <Button
            size="sm"
            variant="outline"
            onClick={() => generateCopy.mutate(platform)}
            loading={generateCopy.isPending}
            disabled={!platform || changePlatform.isPending}
          >
            {copy ? '重新生成平台格式' : '生成平台格式'}
          </Button>
          <span className="text-[11.5px] text-fg-muted">切换后旧平台格式需重新生成；生成计划后需人工批准。</span>
        </div>
        {platformError ? <p className="mt-1 text-[12px] text-ember-400">{platformError}</p> : null}
        {planError ? <p className="mt-1 text-[12px] text-ember-400">{planError}</p> : null}

        {latest ? (
          <div className="mt-2 space-y-1 text-[12px] text-fg-muted">
            <p>
              · 平台 {latest.platform} · 提交于 {new Date(latest.created_at).toLocaleString('zh-CN')}
            </p>
            <p>· 审批有效期至 {new Date(latest.expires_at).toLocaleString('zh-CN')}（过期需重新提交）</p>
            {latest.error_message ? <p className="text-ember-400">· {latest.error_message}</p> : null}
            {latest.status === 'sent' && latest.external_receipt ? (
              <p className="text-moss-400">· 回执 {latest.external_receipt}</p>
            ) : null}
          </div>
        ) : null}

        <div className="mt-3 flex flex-wrap gap-2">
          {open === null ? (
            <Button size="sm" onClick={() => propose.mutate()} loading={busy}>
              申请发布
            </Button>
          ) : null}

          {open?.status === 'proposed' ? (
            <>
              <Button
                size="sm"
                onClick={() => act.mutate({ id: open.id, action: 'approve' })}
                loading={busy}
              >
                批准
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => act.mutate({ id: open.id, action: 'cancel' })}
                loading={busy}
              >
                撤回
              </Button>
            </>
          ) : null}

          {open?.status === 'approved' ? (
            <>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => run.mutate({ id: open.id, live: false })}
                loading={busy}
              >
                演练一次（不发出）
              </Button>
              <Button size="sm" onClick={() => run.mutate({ id: open.id, live: true })} loading={busy}>
                真实发布
              </Button>
            </>
          ) : null}
        </div>

        {propose.isError || act.isError ? (
          <p className="mt-2 text-[12px] text-ember-400">
            {((propose.error ?? act.error) as Error).message}
          </p>
        ) : null}

        {preview ? (
          <div className="mt-3 rounded border border-ink-700 bg-ink-950/40 p-2.5">
            <p className="text-[12px] text-fg-muted">
              演练结果：<span className="text-mist-200">没有发出</span>（sent = false）
            </p>
            <p className="mt-1 text-[12.5px] text-mist-200">
              将要发布：{String(preview.would_send.title ?? '（无标题）')} · {preview.would_send.platform as string}
            </p>
            {preview.blockers.length > 0 ? (
              <div className="mt-1.5 space-y-0.5">
                {preview.blockers.map((b) => (
                  <p key={b} className="text-[12px] text-gold-400">
                    ⚠ {b}
                  </p>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}

        {blocked === 'no_connector' ? (
          <div className="mt-3 rounded border border-ember-400/30 bg-ember-400/5 p-2.5">
            <p className="text-[12.5px] text-ember-400">这条没有发出去。</p>
            <p className="mt-1 text-[12px] text-mist-300">
              该平台还没有配置发布连接器，系统拒绝标记为已发布。接入平台官方接口后才谈得上自动发出。
            </p>
          </div>
        ) : blocked && blocked !== 'no_connector' ? (
          <p className="mt-2 text-[12px] text-ember-400">{blocked}</p>
        ) : null}
      </Card>

      {readiness.isLoading ? <Skeleton className="h-40" /> : null}
      {readiness.data ? <ReadinessCard r={readiness.data} /> : null}

      {copy ? (
        <Card className="p-4" data-testid="platform-copy">
          <div className="flex items-start justify-between gap-3">
            <p className="text-[13px] text-mist-100">目标平台发布格式 · {platformLabel(platform)}</p>
            <p className="text-[11.5px] text-fg-muted">任务 {copy.task_id.slice(0, 8)}</p>
          </div>
          <div className="mt-2 space-y-1.5 text-[12.5px] text-mist-300">
            <p>标题：{copy.title || '（空）'}</p>
            <p className="whitespace-pre-wrap">正文：{copy.caption || '（空）'}</p>
            <p>封面文字：{copy.cover_text || '（空）'}</p>
            <p>话题：{copy.hashtags.length ? copy.hashtags.map((tag) => `#${tag}`).join(' ') : '（空）'}</p>
            <p>平台提醒：{copy.platform_notes.length ? copy.platform_notes.join('；') : '（空）'}</p>
            {copy.guidance_stale ? (
              <p className="text-gold-400">⚠ 平台规则提示可能过期，发布前请到平台后台核实。</p>
            ) : null}
          </div>
        </Card>
      ) : null}

      <Card className="p-4">
        <p className="text-[13px] text-mist-100">登记发布结果（手动）</p>
        <p className="mt-1 text-[12px] text-fg-muted">
          平台发完后把链接填在这里，后面复盘才有依据。这一步永远是人工的。
        </p>
        <div className="mt-3 space-y-2">
          <input className={input} placeholder="发布链接（必填或填备注）" value={url} onChange={(e) => setUrl(e.target.value)} />
          <input className={input} placeholder="账号名（可选）" value={account} onChange={(e) => setAccount(e.target.value)} />
          <input className={input} placeholder="备注（可选）" value={notes} onChange={(e) => setNotes(e.target.value)} />
          <Button size="sm" onClick={() => record.mutate()} loading={record.isPending}>
            记录为已发布
          </Button>
          {record.isError ? <p className="text-[12px] text-ember-400">{(record.error as Error).message}</p> : null}
        </div>
      </Card>

      {records.data && records.data.items.length > 0 ? (
        <Card className="p-4">
          <p className="text-[13px] text-mist-100">发布记录</p>
          <div className="mt-2 space-y-1 text-[12.5px]">
            {records.data.items.map((rec) => (
              <p key={rec.id} className="text-fg-muted">
                · {rec.platform} · {new Date(rec.published_at).toLocaleString('zh-CN')}{' '}
                {rec.post_url ? (
                  <a href={rec.post_url} target="_blank" rel="noreferrer" className="text-ember-400 hover:underline">
                    链接
                  </a>
                ) : null}
              </p>
            ))}
          </div>
        </Card>
      ) : null}
    </div>
  )
}

function ReadinessCard({ r }: { r: Readiness }) {
  return (
    <Card className={cx('p-4', r.ready ? 'border-moss-400/25 bg-moss-400/5' : 'border-gold-400/25 bg-gold-400/5')}>
      <div className="flex items-center justify-between">
        <p className={cx('text-[13px]', r.ready ? 'text-moss-400' : 'text-gold-400')}>
          {r.ready ? '具备发布条件' : '还不能发布'}
        </p>
        <p className="text-[11.5px] text-fg-muted">检查于入口时</p>
      </div>
      <div className="mt-2 space-y-1">
        {r.checks.map((c) => (
          <p key={c.key} className="text-[12.5px]">
            <span className={c.ok ? 'text-moss-400' : c.blocking ? 'text-ember-400' : 'text-gold-400'}>
              {c.ok ? '✓' : c.blocking ? '✕' : '⚠'}
            </span>{' '}
            <span className={c.ok ? 'text-fg-muted' : 'text-mist-200'}>{c.label}</span>
            <span className="ml-2 text-fg-faint">{c.detail}</span>
          </p>
        ))}
      </div>
      <p className="mt-3 rounded border border-ink-700 bg-ink-950/40 p-2 text-[12px] text-mist-300">⚠ {r.note}</p>
    </Card>
  )
}

const input =
  'w-full rounded border border-ink-600 bg-ink-950/60 px-2.5 py-1.5 text-[13px] text-mist-100 outline-none placeholder:text-fg-muted'
