import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Card } from '../../components/ui/primitives'
import { getWorkspaceId, request, type Page } from '../../lib/api-client'
import type { ContentJson, ScriptSection, ScriptSectionImage } from '../../lib/content-types'
import { BEAT_LABELS, beatLabel } from '../../lib/labels'
import type { Asset } from '../../lib/publishing-types'
import { DRAFT_SHAPE_HINTS, type DraftShape } from './script-shapes'

export function ScriptEditor({
  value,
  shape = 'short_video',
  readOnly,
  onChange,
}: {
  value: ContentJson
  shape?: DraftShape
  readOnly: boolean
  onChange: (next: ContentJson) => void
}) {
  const patch = (p: Partial<ContentJson>) => onChange({ ...value, ...p })
  const totalSeconds = value.script_sections.reduce((sum, s) => sum + (Number(s.seconds) || 0), 0)
  const ws = getWorkspaceId() ?? ''
  const canInsertImages = shape === 'article' || shape === 'carousel'
  const [imagePickerSection, setImagePickerSection] = useState<number | null>(null)
  const [imageUrls, setImageUrls] = useState<Record<string, string>>({})

  const patchSection = (index: number, p: Partial<ScriptSection>) =>
    patch({ script_sections: value.script_sections.map((s, i) => (i === index ? { ...s, ...p } : s)) })

  const patchImage = (sectionIndex: number, imageIndex: number, p: Partial<ScriptSectionImage>) => {
    const images = value.script_sections[sectionIndex]?.images ?? []
    patchSection(sectionIndex, { images: images.map((image, i) => (i === imageIndex ? { ...image, ...p } : image)) })
  }

  const removeImage = (sectionIndex: number, imageIndex: number) => {
    const images = value.script_sections[sectionIndex]?.images ?? []
    patchSection(sectionIndex, { images: images.filter((_, i) => i !== imageIndex) })
  }

  const imageAssets = useQuery({
    queryKey: ['script-image-assets', ws, imagePickerSection],
    enabled: imagePickerSection !== null && Boolean(ws) && !readOnly,
    queryFn: async () => {
      const page = await request<Page<Asset>>(`/api/v1/workspaces/${ws}/assets`, {
        params: { asset_type: 'image', limit: 100 },
      })
      const entries = await Promise.all(
        page.items.map(async (asset) => {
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
      const urls = Object.fromEntries(entries) as Record<string, string>
      setImageUrls((prev) => ({ ...prev, ...urls }))
      return { items: page.items, urls }
    },
  })

  useEffect(() => {
    if (!ws || !canInsertImages) return
    const assetIds = Array.from(
      new Set(value.script_sections.flatMap((section) => (section.images ?? []).map((image) => image.asset_id))),
    )
    const missing = assetIds.filter((id) => imageUrls[id] === undefined)
    if (missing.length === 0) return
    let cancelled = false
    Promise.all(
      missing.map(async (id) => {
        try {
          const { download_url } = await request<{ download_url: string }>(
            `/api/v1/workspaces/${ws}/assets/${id}/download-url`,
          )
          return [id, download_url] as const
        } catch {
          return [id, ''] as const
        }
      }),
    ).then((entries) => {
      if (cancelled) return
      setImageUrls((prev) => ({ ...prev, ...Object.fromEntries(entries) }))
    })
    return () => {
      cancelled = true
    }
  }, [ws, value.script_sections, canInsertImages, imageUrls])

  const addAssetImage = (sectionIndex: number, asset: Asset) => {
    const images = value.script_sections[sectionIndex]?.images ?? []
    if (images.length >= 6) return
    if (images.some((image) => image.asset_id === asset.id)) return
    patchSection(sectionIndex, {
      images: [...images, { asset_id: asset.id, filename: asset.filename, alt: '', caption: '' }],
    })
    setImagePickerSection(null)
  }

  return (
    <div className="space-y-3">
      <Card className="p-4">
        <Label>标题</Label>
        <input className={input} readOnly={readOnly} value={value.title} onChange={(e) => patch({ title: e.target.value })} />
        <Label className="mt-3">{shape === 'short_video' ? '开场钩子（前 3 秒）' : '导语 / 首屏标题'}</Label>
        <input className={input} readOnly={readOnly} value={value.hook} onChange={(e) => patch({ hook: e.target.value })} />
        <p className="mt-2 text-[12px] text-fg-muted">{DRAFT_SHAPE_HINTS[shape]}</p>
        {shape === 'short_video' ? (
          <div className="mt-3 grid grid-cols-2 gap-3">
            <div>
              <Label>目标时长（秒）</Label>
              <input
                type="number"
                className={input}
                readOnly={readOnly}
                value={value.target_duration_seconds}
                onChange={(e) => patch({ target_duration_seconds: Number(e.target.value) })}
              />
            </div>
            <div>
              <Label>分段合计</Label>
              <p className={totalSeconds === value.target_duration_seconds ? 'text-[13px] text-moss-400' : 'text-[13px] text-gold-400'}>
                {totalSeconds} 秒 {totalSeconds === value.target_duration_seconds ? '✓ 与目标一致' : `（目标 ${value.target_duration_seconds} 秒）`}
              </p>
            </div>
          </div>
        ) : null}
      </Card>

      <Card className="p-4">
        <div className="mb-2 flex items-center justify-between">
          <p className="text-[13px] text-mist-100">{shape === 'short_video' ? '分段脚本' : shape === 'carousel' ? '卡片 / 分页内容' : shape === 'article' ? '文章小节' : '短帖分段'}</p>
          {!readOnly ? (
            <button
              className="text-[12px] text-ember-400 hover:underline"
              onClick={() =>
                patch({
                  script_sections: [
                    ...value.script_sections,
                    { beat: '', seconds: 5, voiceover: '', visual: '', on_screen_text: '', images: [] },
                  ],
                })
              }
            >
              + 增加一段
            </button>
          ) : null}
        </div>
        <div className="space-y-2">
          {value.script_sections.length === 0 ? (
            <p className="text-[12.5px] text-fg-muted">还没有分段。可以手工加，或点右上「AI 生成脚本」。</p>
          ) : null}
          {value.script_sections.map((s, i) => (
            <div key={i} className="rounded-lg border border-ink-700 p-3">
              <div className="flex items-center gap-2">
                <span className="font-mono text-[11px] text-fg-muted">{String(i + 1).padStart(2, '0')}</span>
                {readOnly ? (
                  <span className="w-28 text-[12.5px] text-mist-200">{beatLabel(s.beat) || '未命名分段'}</span>
                ) : (
                  <select
                    className="w-28 bg-transparent text-[12.5px] text-mist-200 outline-none"
                    value={BEAT_LABELS[s.beat] ? s.beat : ''}
                    onChange={(e) => patchSection(i, { beat: e.target.value })}
                  >
                    <option value="">未命名分段</option>
                    {Object.entries(BEAT_LABELS).map(([key, label]) => (
                      <option key={key} value={key}>{label}</option>
                    ))}
                  </select>
                )}
                <input
                  type="number"
                  className="w-16 rounded border border-ink-700 bg-transparent px-1 text-right text-[12px] text-mist-200 outline-none"
                  readOnly={readOnly}
                  value={s.seconds}
                  onChange={(e) => patchSection(i, { seconds: Number(e.target.value) })}
                />
                <span className="text-[11.5px] text-fg-muted">
                  {shape === 'short_video' ? '秒' : shape === 'carousel' ? '页序（辅助）' : '顺序（辅助）'}
                </span>
                {!readOnly ? (
                  <button
                    className="ml-auto text-[11.5px] text-fg-muted hover:text-ember-400"
                    onClick={() => patch({ script_sections: value.script_sections.filter((_, j) => j !== i) })}
                  >
                    删除
                  </button>
                ) : null}
              </div>
              <textarea
                className="mt-2 w-full resize-y rounded border border-ink-700 bg-ink-950/50 px-2 py-1.5 text-[13px] leading-relaxed text-mist-100 outline-none"
                rows={2}
                readOnly={readOnly}
                placeholder={shape === 'short_video' ? '口播原文（直接可念）' : shape === 'carousel' ? '这一页正文' : '这一节正文'}
                value={s.voiceover}
                onChange={(e) => patchSection(i, { voiceover: e.target.value })}
              />
              <textarea
                className="mt-1.5 w-full resize-y rounded border border-dashed border-ink-700 bg-transparent px-2 py-1.5 text-[12.5px] leading-relaxed text-mist-300 outline-none"
                rows={2}
                readOnly={readOnly}
                placeholder={shape === 'short_video' ? '画面怎么拍（景别 / 动作 / 道具）' : shape === 'carousel' ? '画面 / 排版建议' : '要点 / 证据位置建议'}
                value={s.visual}
                onChange={(e) => patchSection(i, { visual: e.target.value })}
              />
              <input
                className="mt-1.5 w-full rounded border border-ink-700 bg-ink-950/40 px-2 py-1 text-[12px] text-mist-200 outline-none"
                readOnly={readOnly}
                placeholder={shape === 'short_video' ? '屏幕文字' : '页标题 / 小标题'}
                value={s.on_screen_text}
                onChange={(e) => patchSection(i, { on_screen_text: e.target.value })}
              />
              {canInsertImages ? (
                <div className="mt-2 rounded border border-ink-700 bg-ink-950/30 p-2">
                  <div className="mb-2 flex items-center justify-between">
                    <Label>本节图片（最多 6 张）</Label>
                    {!readOnly ? (
                      <button
                        className="text-[12px] text-ember-400 hover:underline"
                        onClick={() => setImagePickerSection(imagePickerSection === i ? null : i)}
                      >
                        插入图片
                      </button>
                    ) : null}
                  </div>
                  {(s.images ?? []).length === 0 ? (
                    <p className="text-[12px] text-fg-muted">还没有图片。图片来自资产中心，保存为新版本后生效。</p>
                  ) : null}
                  {(s.images ?? []).map((image, imageIndex) => (
                    <div key={`${image.asset_id}-${imageIndex}`} className="mt-2 rounded border border-ink-700 p-2">
                      {imageUrls[image.asset_id] ? (
                        <button
                          type="button"
                          className="mb-2 block w-full"
                          onClick={() => window.open(imageUrls[image.asset_id], '_blank', 'noopener,noreferrer')}
                          title="点击查看大图"
                        >
                          <img
                            src={imageUrls[image.asset_id]}
                            alt={image.alt || image.filename || '本节图片'}
                            className="max-h-32 w-full rounded border border-ink-700 object-contain"
                          />
                        </button>
                      ) : (
                        <p className="mb-2 text-[11px] text-gold-400">图片链接加载中或已失效</p>
                      )}
                      <p className="font-mono text-[11px] text-fg-muted">{image.filename || image.asset_id}</p>
                      <input
                        className="mt-1.5 w-full rounded border border-ink-700 bg-ink-950/40 px-2 py-1 text-[12px] text-mist-200 outline-none"
                        readOnly={readOnly}
                        placeholder="图片说明（alt）"
                        value={image.alt ?? ''}
                        onChange={(e) => patchImage(i, imageIndex, { alt: e.target.value })}
                      />
                      <input
                        className="mt-1.5 w-full rounded border border-ink-700 bg-ink-950/40 px-2 py-1 text-[12px] text-mist-200 outline-none"
                        readOnly={readOnly}
                        placeholder="图注"
                        value={image.caption ?? ''}
                        onChange={(e) => patchImage(i, imageIndex, { caption: e.target.value })}
                      />
                      {!readOnly ? (
                        <button
                          className="mt-2 text-[11.5px] text-fg-muted hover:text-ember-400"
                          onClick={() => removeImage(i, imageIndex)}
                        >
                          移除图片
                        </button>
                      ) : null}
                    </div>
                  ))}
                  {imagePickerSection === i ? (
                    <div className="mt-2 rounded border border-ink-700 bg-ink-950/60 p-2">
                      <Label>从资产中心选择图片</Label>
                      {imageAssets.isLoading ? <p className="mt-1 text-[12px] text-fg-muted">加载图片中…</p> : null}
                      {imageAssets.isError ? <p className="mt-1 text-[12px] text-ember-400">加载图片失败，请稍后重试。</p> : null}
                      {!imageAssets.isLoading && (imageAssets.data?.items.length ?? 0) === 0 ? (
                        <p className="mt-1 text-[12px] text-fg-muted">资产中心还没有图片，请先上传。</p>
                      ) : null}
                      <div className="mt-2 grid gap-2 sm:grid-cols-2">
                        {(imageAssets.data?.items ?? []).map((asset) => (
                          <button
                            key={asset.id}
                            type="button"
                            className="flex items-center gap-2 rounded border border-ink-700 p-2 text-left hover:border-ember-500"
                            onClick={() => addAssetImage(i, asset)}
                          >
                            {imageUrls[asset.id] ? (
                              <img src={imageUrls[asset.id]} alt="" className="h-12 w-12 rounded object-cover" />
                            ) : (
                              <span className="h-12 w-12 rounded bg-ink-800" />
                            )}
                            <span className="min-w-0 truncate text-[12px] text-mist-200">{asset.filename}</span>
                          </button>
                        ))}
                      </div>
                    </div>
                  ) : null}
                </div>
              ) : null}
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-3 md:grid-cols-2">
        <Card className="p-4">
          <Label>发布文案</Label>
          <textarea
            className={textarea}
            rows={4}
            readOnly={readOnly}
            value={value.caption}
            onChange={(e) => patch({ caption: e.target.value })}
          />
          <Label className="mt-2">话题标签（逗号分隔）</Label>
          <input
            className={input}
            readOnly={readOnly}
            value={value.hashtags.join(', ')}
            onChange={(e) => patch({ hashtags: e.target.value.split(/[,，]/).map((x) => x.trim()).filter(Boolean) })}
          />
          <Label className="mt-2">行动号召</Label>
          <input className={input} readOnly={readOnly} value={value.cta} onChange={(e) => patch({ cta: e.target.value })} />
        </Card>
        <Card className="p-4">
          <Label>{shape === 'short_video' ? '拍摄注意事项 / 合规红线' : '发布注意事项 / 合规红线'}</Label>
          <textarea
            className={textarea}
            rows={4}
            readOnly={readOnly}
            value={value.notes}
            onChange={(e) => patch({ notes: e.target.value })}
          />
          {shape === 'short_video' ? (
            <>
              <Label className="mt-2">口播全文（自动拼接，可改）</Label>
              <textarea
                className={textarea}
                rows={5}
                readOnly={readOnly}
                value={value.voiceover}
                onChange={(e) => patch({ voiceover: e.target.value })}
              />
            </>
          ) : null}
        </Card>
      </div>
    </div>
  )
}

const input =
  'mt-1 w-full rounded border border-ink-600 bg-ink-950/60 px-2.5 py-1.5 text-[13px] text-mist-100 outline-none'
const textarea = `${input} resize-y leading-relaxed`

function Label({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return <p className={`text-[12px] text-fg-muted ${className}`}>{children}</p>
}
