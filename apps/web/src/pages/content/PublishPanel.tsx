import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Button, Card, Skeleton } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import type { Readiness } from '../../lib/publishing-types'

export function PublishPanel({ contentId }: { contentId: string }) {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const [url, setUrl] = useState('')
  const [account, setAccount] = useState('')
  const [notes, setNotes] = useState('')

  const readiness = useQuery({
    queryKey: ['readiness', ws, contentId],
    queryFn: () => request<Readiness>(`/api/v1/workspaces/${ws}/contents/${contentId}/readiness`),
  })

  const record = useMutation({
    mutationFn: () =>
      request<unknown>(`/api/v1/workspaces/${ws}/contents/${contentId}/publish-records`, {
        method: 'POST',
        body: {
          platform: 'shipinhao',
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
    queryFn: () => request<Page<{ id: string; platform: string; published_at: string; post_url: string | null }>>(
      `/api/v1/workspaces/${ws}/publish-records?content_id=${contentId}`,
    ),
  })

  if (readiness.isLoading) return <Skeleton className="h-40" />
  const r = readiness.data

  return (
    <div className="space-y-3">
      {r ? (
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
      ) : null}

      <Card className="p-4">
        <p className="text-[13px] text-mist-100">登记发布结果（手动）</p>
        <p className="mt-1 text-[12px] text-fg-muted">
          本系统不会替你发布。你在平台发完后，把链接填在这里，后面复盘才有依据。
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

const input =
  'w-full rounded border border-ink-600 bg-ink-950/60 px-2.5 py-1.5 text-[13px] text-mist-100 outline-none placeholder:text-fg-muted'
