import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { Button, Card, EmptyState, ErrorState, Skeleton } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import { ASSET_TYPE_LABELS, formatBytes, type Asset } from '../../lib/publishing-types'

const FILTERS = ['all', 'image', 'video', 'audio', 'document'] as const

export function AssetsPage() {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const fileRef = useRef<HTMLInputElement>(null)
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('all')
  const [status, setStatus] = useState<string | null>(null)
  const [offset, setOffset] = useState(0)
  const pageSize = 20

  const assets = useQuery({
    queryKey: ['assets', ws, filter, offset],
    queryFn: () =>
      request<Page<Asset>>(`/api/v1/workspaces/${ws}/assets`, {
        params: { limit: pageSize, offset, ...(filter === 'all' ? {} : { asset_type: filter }) },
      }),
  })

  const upload = useMutation({
    mutationFn: async (file: File) => {
      // 1) ask for a signed URL, 2) PUT the bytes, 3) confirm — same flow S3 would use.
      const created = await request<{ asset: Asset; upload_url: string; method: string }>(
        `/api/v1/workspaces/${ws}/assets/upload-url`,
        {
          method: 'POST',
          body: { filename: file.name, mime_type: file.type, size_bytes: file.size, tags: [] },
        },
      )
      const put = await fetch(created.upload_url, { method: created.method, body: file })
      if (!put.ok) throw new Error(`上传失败（${put.status}）`)
      await request(`/api/v1/workspaces/${ws}/assets/${created.asset.id}/complete`, { method: 'POST' })
      return created.asset
    },
    onSuccess: (a) => {
      setStatus(`已上传：${a.filename}`)
      setOffset(0)
      void qc.invalidateQueries({ queryKey: ['assets', ws] })
    },
    onError: (e) => setStatus(`上传失败：${(e as Error).message}`),
  })

  return (
    <div className="mx-auto max-w-5xl px-8 py-10">
      <header className="mb-6 flex items-end justify-between">
        <div>
          <h1 className="mt-1 font-display text-[28px] text-mist-100">资产中心</h1>
          <p className="mt-1 text-[13px] text-mist-300">封面、成片、素材。上传后可以在内容里引用。</p>
        </div>
        <div>
          <input
            ref={fileRef}
            type="file"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) upload.mutate(f)
            }}
          />
          <Button onClick={() => fileRef.current?.click()} loading={upload.isPending}>
            上传素材
          </Button>
        </div>
      </header>

      {status ? <p className="mb-3 text-[12.5px] text-mist-300">{status}</p> : null}

      <div className="mb-4 flex gap-2 text-[12.5px]">
        {FILTERS.map((f) => (
          <button
            key={f}
            onClick={() => {
              setFilter(f)
              setOffset(0)
            }}
            className={
              filter === f
                ? 'rounded-full border border-ember-500/50 px-3 py-1 text-mist-100'
                : 'rounded-full border border-ink-700 px-3 py-1 text-fg-muted hover:text-mist-300'
            }
          >
            {f === 'all' ? '全部' : ASSET_TYPE_LABELS[f]}
          </button>
        ))}
      </div>

      {assets.isLoading ? (
        <Skeleton className="h-32" />
      ) : assets.isError ? (
        <ErrorState error={assets.error} />
      ) : assets.data!.items.length === 0 ? (
        <EmptyState title="还没有素材" body="点右上「上传素材」开始。支持图片、视频、音频、PDF。" />
      ) : (
        <div className="grid gap-2 sm:grid-cols-2">
          {assets.data!.items.map((a) => (
            <Card key={a.id} className="p-3">
              <p className="truncate text-[13px] text-mist-100">{a.filename}</p>
              <p className="mt-1 text-[11.5px] text-fg-muted">
                {ASSET_TYPE_LABELS[a.asset_type] ?? a.asset_type} · {formatBytes(a.size_bytes)} ·{' '}
                {new Date(a.created_at).toLocaleDateString('zh-CN')}
              </p>
              {a.tags.length > 0 ? <p className="mt-1 text-[11.5px] text-fg-faint">{a.tags.join(' / ')}</p> : null}
            </Card>
          ))}
        </div>
      )}
      {(assets.data?.total ?? 0) > pageSize ? (
        <div className="mt-4 flex items-center justify-between text-[12px] text-fg-muted">
          <span>共 {assets.data?.total} 个素材</span>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - pageSize))}>
              上一页
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={!assets.data?.next_cursor}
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
