import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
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
              {a.content_id ? (
                <p className="mt-1 truncate text-[11.5px] text-fg-faint">
                  内容：
                  <Link className="underline underline-offset-2 hover:text-mist-300" to={`/contents/${a.content_id}`}>
                    {contentTitle(a.content_id)}
                  </Link>
                </p>
              ) : null}
              {a.usage_rights_notes ? <p className="mt-1 text-[11.5px] text-fg-faint">使用权：{a.usage_rights_notes}</p> : null}
              {editing === a.id ? (
                <div className="mt-3 space-y-2 border-t border-ink-700 pt-3">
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
                  <div className="flex gap-2">
                    <Button size="sm" onClick={() => edit.mutate(a.id)} loading={edit.isPending}>保存</Button>
                    <Button size="sm" variant="outline" onClick={() => setEditing(null)}>取消</Button>
                  </div>
                </div>
              ) : (
                <div className="mt-2 flex gap-2">
                  <Button size="sm" variant="outline" onClick={() => beginEdit(a)}>编辑信息</Button>
                  <Button
                    size="sm"
                    variant="outline"
                    loading={
                      download.isPending && (download.variables as Asset | undefined)?.id === a.id
                    }
                    onClick={() => download.mutate(a)}
                  >
                    获取下载链接
                  </Button>
                </div>
              )}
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
