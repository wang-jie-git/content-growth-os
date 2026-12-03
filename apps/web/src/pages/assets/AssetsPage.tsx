import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, EmptyState, ErrorState, Field, Skeleton, inputClass } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import type { Content } from '../../lib/content-types'
import { ASSET_TYPE_LABELS, formatBytes, type Asset } from '../../lib/publishing-types'

const FILTERS = ['all', 'image', 'video', 'audio', 'document'] as const

export function AssetsPage() {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const fileRef = useRef<HTMLInputElement>(null)
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('all')
  const [status, setStatus] = useState<string | null>(null)
  const [offset, setOffset] = useState(0)
  const [file, setFile] = useState<File | null>(null)
  const [tags, setTags] = useState('')
  const [rights, setRights] = useState('')
  const [contentId, setContentId] = useState('')
  const [editing, setEditing] = useState<string | null>(null)
  const [editTags, setEditTags] = useState('')
  const [editRights, setEditRights] = useState('')
  const [editContentId, setEditContentId] = useState('')
  const [preview, setPreview] = useState<{ asset: Asset; url: string } | null>(null)
  const [viewMode, setViewMode] = useState<'grid' | 'list'>('list')
  const pageSize = 20

  const contents = useQuery({
    queryKey: ['assets-content-options', ws],
    queryFn: () => request<Page<Content>>(`/api/v1/workspaces/${ws}/contents`, { params: { limit: 100 } }),
  })
  const contentTitle = (id: string | null) => {
    if (!id) return null
    return contents.data?.items.find((content) => content.id === id)?.title ?? '已关联内容'
  }

  const assets = useQuery({
    queryKey: ['assets', ws, filter, offset],
    queryFn: () =>
      request<Page<Asset>>(`/api/v1/workspaces/${ws}/assets`, {
        params: { limit: pageSize, offset, ...(filter === 'all' ? {} : { asset_type: filter }) },
      }),
  })

  const thumbnailQuery = useQuery({
    queryKey: ['asset-thumbnails', ws, assets.data?.items.map((a) => a.id).join(',')],
    enabled: (assets.data?.items.length ?? 0) > 0,
    queryFn: async () => {
      const entries = await Promise.all(
        (assets.data?.items ?? []).map(async (asset) => {
          try {
            const { download_url } = await request<{ download_url: string }>(
              `/api/v1/workspaces/${ws}/assets/${asset.id}/download-url`,
            )
            return [asset.id, download_url] as const
          } catch {
            return [asset.id, ''] as const
          }
        }),
      )
      return Object.fromEntries(entries.filter(([, url]) => url))
    },
  })

  const upload = useMutation({
    mutationFn: async (selected: File) => {
      // 1) ask for a signed URL, 2) PUT the bytes, 3) confirm — same flow S3 would use.
      const created = await request<{ asset: Asset; upload_url: string; method: string }>(
        `/api/v1/workspaces/${ws}/assets/upload-url`,
        {
          method: 'POST',
          body: {
            filename: selected.name,
            mime_type: selected.type,
            size_bytes: selected.size,
            tags: tags
              .split(/[,，]/)
              .map((tag) => tag.trim())
              .filter(Boolean),
            usage_rights_notes: rights.trim() || null,
            content_id: contentId || null,
          },
        },
      )
      const put = await fetch(created.upload_url, {
        method: created.method,
        headers: { 'Content-Type': selected.type },
        body: selected,
      })
      if (!put.ok) throw new Error(`上传失败（${put.status}）`)
      await request(`/api/v1/workspaces/${ws}/assets/${created.asset.id}/complete`, { method: 'POST' })
      return created.asset
    },
    onSuccess: (a) => {
      setStatus(`已上传：${a.filename}`)
      setFile(null)
      setTags('')
      setRights('')
      setContentId('')
      if (fileRef.current) fileRef.current.value = ''
      setOffset(0)
      void qc.invalidateQueries({ queryKey: ['assets', ws] })
    },
    onError: (e) => setStatus(`上传失败：${(e as Error).message}`),
  })

  const previewMutation = useMutation({
    mutationFn: async (asset: Asset) => {
      const { download_url } = await request<{ download_url: string }>(
        `/api/v1/workspaces/${ws}/assets/${asset.id}/download-url`,
      )
      return { asset, url: download_url }
    },
    onSuccess: (value) => setPreview(value),
    onError: (e) => setStatus(`获取预览失败：${(e as Error).message}`),
  })

  const download = useMutation({
    mutationFn: async (asset: Asset) => {
      const { download_url } = await request<{ download_url: string }>(
        `/api/v1/workspaces/${ws}/assets/${asset.id}/download-url`,
      )
      window.open(download_url, '_blank', 'noopener')
      return asset
    },
    onError: (e) => setStatus(`获取下载地址失败：${(e as Error).message}`),
  })

  const edit = useMutation({
    mutationFn: async (assetId: string) => {
      return request<Asset>(`/api/v1/workspaces/${ws}/assets/${assetId}`, {
        method: 'PATCH',
        body: {
          tags: editTags
            .split(/[,，]/)
            .map((tag) => tag.trim())
            .filter(Boolean),
          usage_rights_notes: editRights.trim() || null,
          content_id: editContentId || null,
        },
      })
    },
    onSuccess: (asset) => {
      setStatus(`已更新：${asset.filename}`)
      setEditing(null)
      void qc.invalidateQueries({ queryKey: ['assets', ws] })
      void qc.invalidateQueries({ queryKey: ['readiness'] })
    },
    onError: (e) => setStatus(`更新失败：${(e as Error).message}`),
  })

  const beginEdit = (asset: Asset) => {
    setEditing(asset.id)
    setEditTags(asset.tags.join(', '))
    setEditRights(asset.usage_rights_notes ?? '')
    setEditContentId(asset.content_id ?? '')
  }

  useEffect(() => {
    if (!preview) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setPreview(null)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [preview])

  return (
    <div className="mx-auto max-w-5xl px-8 py-10">
      <header className="mb-6 flex items-end justify-between">
        <div>
          <h1 className="mt-1 font-display text-[28px] text-mist-100">资产中心</h1>
          <p className="mt-1 text-[13px] text-mist-300">
            封面、成片、素材。上传后可以在内容里引用；下载链接 15 分钟内有效。
          </p>
        </div>
        <div>
          <input
            ref={fileRef}
            type="file"
            className="hidden"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          <Button onClick={() => fileRef.current?.click()}>{file ? '换一个文件' : '选择文件'}</Button>
        </div>
      </header>

      {status ? <p className="mb-3 text-[12.5px] text-mist-300">{status}</p> : null}
      {file ? (
        <Card className="mb-4 p-4">
          <p className="mb-3 truncate text-[13px] text-mist-100">待上传：{file.name}</p>
          <div className="grid gap-3 md:grid-cols-2">
            <Field label="标签" hint="逗号分隔，之后可以按标签检索">
              <input className={inputClass} value={tags} onChange={(e) => setTags(e.target.value)} placeholder="封面, 秋冬, 通勤" />
            </Field>
            <Field label="使用权/备注" hint="例如：自有拍摄，可商用；或模特授权期限">
              <input className={inputClass} value={rights} onChange={(e) => setRights(e.target.value)} placeholder="自有拍摄，可商用" />
            </Field>
            <Field label="关联内容（可选）" hint="关联后，这条素材会出现在该内容的发布检查里">
              <select className={inputClass} value={contentId} onChange={(e) => setContentId(e.target.value)}>
                <option value="">不关联</option>
                {(contents.data?.items ?? []).map((content) => (
                  <option key={content.id} value={content.id}>{content.title}</option>
                ))}
              </select>
            </Field>
          </div>
          <div className="mt-3 flex items-center gap-3">
            <Button onClick={() => upload.mutate(file)} loading={upload.isPending}>
              上传素材
            </Button>
            {upload.isError ? <span className="text-[12.5px] text-ember-400">{(upload.error as Error).message}</span> : null}
          </div>
        </Card>
      ) : null}

      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 text-[12.5px]">
        <div className="flex flex-wrap gap-2">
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
        <div className="flex items-center gap-1 rounded-md border border-ink-700 p-0.5" aria-label="显示模式">
          <button
            aria-label="卡片模式"
            aria-pressed={viewMode === 'grid'}
            onClick={() => setViewMode('grid')}
            className={viewMode === 'grid' ? 'rounded px-2 py-1 text-mist-100' : 'rounded px-2 py-1 text-fg-muted hover:text-mist-300'}
          >
            卡片
          </button>
          <button
            aria-label="列表模式"
            aria-pressed={viewMode === 'list'}
            onClick={() => setViewMode('list')}
            className={viewMode === 'list' ? 'rounded px-2 py-1 text-mist-100' : 'rounded px-2 py-1 text-fg-muted hover:text-mist-300'}
          >
            列表
          </button>
        </div>
      </div>

      {assets.isLoading ? (
        <Skeleton className="h-32" />
      ) : assets.isError ? (
        <ErrorState error={assets.error} />
      ) : assets.data!.items.length === 0 ? (
        <EmptyState title="还没有素材" body="点右上「上传素材」开始。支持图片、视频、音频、PDF。" />
      ) : (
        <div className={viewMode === 'grid' ? 'grid gap-2 sm:grid-cols-3 lg:grid-cols-4' : 'divide-y divide-ink-700 rounded-lg border border-ink-700'}>
          {assets.data!.items.map((a) => (
            <div
              key={a.id}
              className={
                viewMode === 'grid'
                  ? 'relative overflow-hidden rounded-lg border border-ink-700 bg-ink-900/60'
                  : 'flex items-center gap-2 px-2 py-1.5'
              }
            >
              <button
                type="button"
                aria-label={`预览 ${a.filename}`}
                title={`预览 ${a.filename}`}
                onClick={() => previewMutation.mutate(a)}
                className={
                  viewMode === 'grid'
                    ? 'relative h-20 w-full overflow-hidden bg-ink-800'
                    : 'size-10 shrink-0 overflow-hidden rounded border border-ink-700 bg-ink-800'
                }
              >
                <AssetThumbnail asset={a} url={thumbnailQuery.data?.[a.id]} compact={viewMode === 'list'} />
              </button>
              <div className={viewMode === 'grid' ? 'w-full space-y-0.5 bg-ink-950/70 p-2 backdrop-blur-sm' : 'min-w-0 flex-1'}>
                <p className={viewMode === 'grid' ? 'inline-block max-w-full truncate rounded bg-black/35 px-1 py-0.5 text-[12px] text-mist-100' : 'truncate text-[12.5px] text-mist-100'}>
                  {a.filename}
                </p>
                <p className={viewMode === 'grid' ? 'truncate text-[10.5px] text-fg-muted' : 'truncate text-[10.5px] text-fg-muted'}>
                  {ASSET_TYPE_LABELS[a.asset_type] ?? a.asset_type} · {formatBytes(a.size_bytes)} ·{' '}
                  {new Date(a.created_at).toLocaleDateString('zh-CN')}
                  {a.tags.length > 0 ? ` · ${a.tags.join(' / ')}` : ''}
                </p>
                {!editing && a.content_id ? (
                  <Link
                    className="hidden truncate text-[10.5px] text-fg-faint underline underline-offset-2 hover:text-mist-300 sm:block"
                    to={`/contents/${a.content_id}`}
                    title={contentTitle(a.content_id) ?? undefined}
                  >
                    内容：{contentTitle(a.content_id)}
                  </Link>
                ) : null}
                {editing === a.id ? (
                  <div className="mt-2 grid gap-2 sm:grid-cols-3">
                    <input
                      aria-label="编辑标签"
                      className={inputClass}
                      value={editTags}
                      onChange={(e) => setEditTags(e.target.value)}
                      placeholder="标签，逗号分隔"
                    />
                    <input
                      aria-label="编辑使用权"
                      className={inputClass}
                      value={editRights}
                      onChange={(e) => setEditRights(e.target.value)}
                      placeholder="使用权/备注"
                    />
                    <select
                      aria-label="编辑关联内容"
                      className={inputClass}
                      value={editContentId}
                      onChange={(e) => setEditContentId(e.target.value)}
                    >
                      <option value="">不关联内容</option>
                      {(contents.data?.items ?? []).map((content) => (
                        <option key={content.id} value={content.id}>{content.title}</option>
                      ))}
                    </select>
                    <div className="flex gap-1 sm:col-span-3">
                      <Button size="sm" onClick={() => edit.mutate(a.id)} loading={edit.isPending}>保存</Button>
                      <Button size="sm" variant="outline" onClick={() => setEditing(null)}>取消</Button>
                    </div>
                  </div>
                ) : null}
              </div>
              {editing === a.id ? null : (
                <div
                  className={
                    viewMode === 'grid'
                      ? 'absolute right-1 top-1 flex gap-0.5 rounded-md border border-white/10 bg-black/35 p-0.5 backdrop-blur-sm'
                      : 'flex shrink-0 gap-1'
                  }
                >
                  <Button
                    size="sm"
                    variant="ghost"
                    className={viewMode === 'grid' ? 'size-6 px-0 text-mist-100/80 hover:bg-white/10 hover:text-mist-100' : 'size-7 px-0'}
                    title="编辑信息"
                    aria-label={`编辑 ${a.filename}`}
                    onClick={() => beginEdit(a)}
                  >
                    <span aria-hidden="true">✎</span>
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    className={viewMode === 'grid' ? 'size-6 px-0 text-mist-100/80 hover:bg-white/10 hover:text-mist-100' : 'size-7 px-0'}
                    title="预览"
                    aria-label={`预览 ${a.filename}`}
                    loading={previewMutation.isPending && (previewMutation.variables as Asset | undefined)?.id === a.id}
                    onClick={() => previewMutation.mutate(a)}
                  >
                    <span aria-hidden="true">👁</span>
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    className={viewMode === 'grid' ? 'size-6 px-0 text-mist-100/80 hover:bg-white/10 hover:text-mist-100' : 'size-7 px-0'}
                    title="获取下载链接"
                    aria-label={`获取 ${a.filename} 的下载链接`}
                    loading={download.isPending && (download.variables as Asset | undefined)?.id === a.id}
                    onClick={() => download.mutate(a)}
                  >
                    <span aria-hidden="true">↧</span>
                  </Button>
                </div>
              )}
            </div>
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

      {preview ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-6"
          role="dialog"
          aria-modal="true"
          aria-label={`预览 ${preview.asset.filename}`}
          onClick={() => setPreview(null)}
        >
          <div
            className="flex max-h-full w-full max-w-5xl flex-col overflow-hidden rounded-lg border border-ink-700 bg-ink-900"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="flex items-center justify-between gap-4 border-b border-ink-700 px-4 py-3">
              <div className="min-w-0">
                <p className="truncate text-[13px] text-mist-100">{preview.asset.filename}</p>
                <p className="mt-0.5 text-[11px] text-fg-muted">
                  {ASSET_TYPE_LABELS[preview.asset.asset_type] ?? preview.asset.asset_type} ·{' '}
                  {formatBytes(preview.asset.size_bytes)}
                </p>
              </div>
              <Button size="sm" variant="outline" onClick={() => setPreview(null)}>关闭</Button>
            </div>
            <div className="min-h-0 flex-1 overflow-auto bg-black/40 p-4">
              {preview.asset.asset_type === 'image' ? (
                <img
                  className="mx-auto max-h-[72vh] max-w-full object-contain"
                  src={preview.url}
                  alt={preview.asset.filename}
                />
              ) : null}
              {preview.asset.asset_type === 'video' ? (
                <video className="mx-auto max-h-[72vh] max-w-full" src={preview.url} controls autoPlay>
                  当前浏览器不支持视频预览。
                </video>
              ) : null}
              {preview.asset.asset_type === 'audio' ? (
                <div className="mx-auto max-w-2xl py-10">
                  <audio className="w-full" src={preview.url} controls autoPlay>
                    当前浏览器不支持音频预览。
                  </audio>
                </div>
              ) : null}
              {(preview.asset.asset_type === 'document' || preview.asset.asset_type === 'other') ? (
                <div className="space-y-3">
                  <iframe className="h-[72vh] w-full rounded border border-ink-700 bg-white" src={preview.url} title={preview.asset.filename} />
                  <p className="text-center text-[11.5px] text-fg-muted">
                    如果文档没有在窗口内显示，可{' '}
                    <a className="underline underline-offset-2 hover:text-mist-100" href={preview.url} target="_blank" rel="noopener noreferrer">
                      在新标签打开
                    </a>
                    。
                  </p>
                </div>
              ) : null}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  )
}


function AssetThumbnail({ asset, url, compact = false }: { asset: Asset; url?: string; compact?: boolean }) {
  if (asset.asset_type === 'image' && url) {
    return <img className="h-full w-full object-cover" src={url} alt={asset.filename} />
  }
  if (asset.asset_type === 'video') {
    return (
      <div className="relative h-full w-full">
        {url ? <video className="h-full w-full object-cover" src={url} muted preload="metadata" /> : null}
        <span className="absolute inset-0 flex items-center justify-center bg-black/35 text-mist-100" aria-hidden="true">
          {compact ? '▶' : '▷'}
        </span>
      </div>
    )
  }
  if (asset.asset_type === 'audio') {
    return (
      <div className="flex h-full w-full flex-col items-center justify-center text-fg-muted">
        <span className={compact ? 'text-base' : 'text-2xl'} aria-hidden="true">♫</span>
        {compact ? null : <span className="text-[11px]">音频</span>}
      </div>
    )
  }
  return (
    <div className="flex h-full w-full flex-col items-center justify-center text-fg-muted">
      <span className={compact ? 'text-base' : 'text-2xl'} aria-hidden="true">▤</span>
      {compact ? null : <span className="text-[11px]">{ASSET_TYPE_LABELS[asset.asset_type] ?? '文件'}</span>}
    </div>
  )
}
